"""
EdgeMind NPU - llama.cpp Engine
Inference engine using llama-cpp-python for GGUF model support.
"""

import time
import logging
import os
from typing import Optional, List, Dict, Generator

from src.ai_engine.base import (
    BaseEngine, EngineState, EngineStatus, EngineError,
    GenerationConfig, GenerationResult,
    build_chat_prompt, detect_chat_template, stop_sequences_for,
)

logger = logging.getLogger(__name__)

# Tokens kept free so generation never starts with a completely full context
_CONTEXT_SAFETY = 16


class LlamaCppEngine(BaseEngine):
    """
    Inference engine powered by llama-cpp-python.
    Supports GGUF models with GPU offloading via CUDA/Metal/Vulkan builds.
    """

    def __init__(self):
        super().__init__()
        self._llm = None
        self._model_path = ""
        self._gpu_layers = 0
        self._n_threads = 4
        self._backend_name = "llamacpp"
        self._chat_template = "chatml"

    # ── loading ──────────────────────────────────────────────────

    def load_model(self, model_path: str, model_id: str = "",
                   gpu_layers: int = 0, n_threads: int = 4,
                   context_length: int = 4096, n_batch: int = 512,
                   **kwargs) -> bool:
        """Load a GGUF model using llama-cpp-python."""
        self._last_error = ""
        try:
            from llama_cpp import Llama
        except ImportError:
            self._last_error = (
                "llama-cpp-python is not installed "
                "(pip install llama-cpp-python)."
            )
            logger.error(self._last_error)
            self._state = EngineState.ERROR
            return False

        if not os.path.isfile(model_path):
            self._last_error = f"Model file not found: {model_path}"
            logger.error(self._last_error)
            self._state = EngineState.ERROR
            return False

        self._state = EngineState.LOADING
        self._model_id = model_id
        self._model_name = os.path.basename(model_path)
        self._model_path = model_path
        self._gpu_layers = max(0, int(gpu_layers))
        self._context_length = int(context_length)
        self._n_threads = max(1, int(n_threads))
        self._chat_template = detect_chat_template(
            model_id=model_id, model_name=self._model_name
        )

        try:
            start = time.time()
            self._llm = Llama(
                model_path=model_path,
                n_ctx=self._context_length,
                n_gpu_layers=self._gpu_layers,
                n_threads=self._n_threads,
                n_batch=n_batch,
                verbose=False,
                use_mmap=True,
                use_mlock=False,
            )
            self._load_time_ms = (time.time() - start) * 1000
            self._state = EngineState.READY
            device = "GPU" if self._gpu_layers > 0 else "CPU"
            logger.info(
                f"Model loaded: {model_id} on {device} "
                f"({self._load_time_ms:.0f}ms, {self._gpu_layers} GPU layers)"
            )
            return True

        except Exception as e:
            self._last_error = f"Failed to load model: {e}"
            logger.error(self._last_error)
            self._state = EngineState.ERROR
            self._llm = None
            return False

    # ── tokens ───────────────────────────────────────────────────

    def count_tokens(self, text: str) -> int:
        if self._llm is not None:
            try:
                return len(self._llm.tokenize(
                    text.encode("utf-8", errors="ignore"),
                    add_bos=False, special=True))
            except Exception:
                pass
        return super().count_tokens(text)

    def _prepare(self, messages: List[Dict[str, str]],
                 config: GenerationConfig):
        """Build the prompt and a max_tokens value that fits the context."""
        prompt = build_chat_prompt(messages, self._chat_template)
        prompt_tokens = self.count_tokens(prompt)
        room = self._context_length - prompt_tokens - _CONTEXT_SAFETY
        if room < 16:
            raise EngineError(
                "The conversation is too long for the model's context window. "
                "Start a new chat or raise 'Context Length' in Settings."
            )
        return prompt, min(config.max_tokens, room)

    def _stops(self, config: GenerationConfig) -> List[str]:
        stops = stop_sequences_for(self._chat_template)
        for seq in config.stop_sequences:
            if seq and seq not in stops:
                stops.append(seq)
        return stops

    # ── generation ───────────────────────────────────────────────

    def generate(self, messages: List[Dict[str, str]],
                 config: Optional[GenerationConfig] = None) -> GenerationResult:
        """Generate a complete response (non-streaming)."""
        if not self.is_ready or self._llm is None:
            raise EngineError("Model not loaded.")
        config = config or GenerationConfig()
        start_time = time.time()
        text_parts: List[str] = []
        finish = "stop"

        # Reuse the streaming path so stop requests work here too.
        for piece in self.generate_stream(messages, config):
            text_parts.append(piece)
        if self._stop_event.is_set():
            finish = "stopped"

        elapsed = (time.time() - start_time) * 1000
        text = "".join(text_parts)
        tokens = self.count_tokens(text)
        return GenerationResult(
            text=text,
            tokens_generated=tokens,
            tokens_per_second=(tokens / (elapsed / 1000)) if elapsed > 0 else 0,
            total_time_ms=elapsed,
            finish_reason=finish,
            backend_used=self._backend_name,
            device_used="GPU" if self._gpu_layers > 0 else "CPU",
            model_id=self._model_id,
        )

    def generate_stream(self, messages: List[Dict[str, str]],
                        config: Optional[GenerationConfig] = None
                        ) -> Generator[str, None, None]:
        """Generate text with streaming output.

        Raises EngineError on failure. The engine always returns to READY
        afterwards (also when the consumer stops iterating), so a stopped or
        failed reply never leaves the model stuck in the GENERATING state.
        """
        if not self.is_ready or self._llm is None:
            raise EngineError("Model not loaded.")
        config = config or GenerationConfig()

        if not self._gen_lock.acquire(timeout=10):
            raise EngineError("The model is busy with another request.")
        self._stop_event.clear()
        self._state = EngineState.GENERATING
        stream = None
        try:
            prompt, max_tokens = self._prepare(messages, config)
            stream = self._llm(
                prompt,
                max_tokens=max_tokens,
                temperature=config.temperature,
                top_p=config.top_p,
                top_k=config.top_k,
                repeat_penalty=config.repeat_penalty,
                stop=self._stops(config),
                echo=False,
                stream=True,
            )
            for chunk in stream:
                if self._stop_event.is_set():
                    break
                choices = chunk.get("choices") if chunk else None
                if not choices:
                    continue
                choice = choices[0]
                # Completion API streams carry "text"; chat-style
                # deltas carry "delta"."content" - support both.
                text = choice.get("text") or \
                    (choice.get("delta") or {}).get("content", "")
                if text:
                    yield text
        except EngineError:
            raise
        except GeneratorExit:
            raise
        except Exception as e:
            logger.error(f"Streaming error: {e}", exc_info=True)
            raise EngineError(f"Generation failed: {e}") from e
        finally:
            if stream is not None and hasattr(stream, "close"):
                try:
                    stream.close()
                except Exception:
                    pass
            if self._state == EngineState.GENERATING:
                self._state = EngineState.READY
            self._gen_lock.release()

    # ── lifecycle ────────────────────────────────────────────────

    def unload_model(self):
        """Release model resources."""
        self.stop_generation()
        # Wait for any in-flight generation to unwind before freeing the model.
        if self._gen_lock.acquire(timeout=5):
            try:
                if self._llm is not None:
                    try:
                        close = getattr(self._llm, "close", None)
                        if callable(close):
                            close()
                    except Exception as e:
                        logger.debug(f"llama close failed: {e}")
                    self._llm = None
                    import gc
                    gc.collect()
                    logger.info(f"Model unloaded: {self._model_id}")
            finally:
                self._gen_lock.release()
        else:
            logger.warning("Unload requested while busy; dropping reference only")
            self._llm = None

        self._state = EngineState.UNLOADED
        self._model_id = ""
        self._model_name = ""

    def get_status(self) -> EngineStatus:
        return EngineStatus(
            state=self._state,
            model_id=self._model_id,
            model_name=self._model_name,
            backend=self._backend_name,
            device="GPU" if self._gpu_layers > 0 else "CPU",
            error_message=self._last_error,
        )

    def get_memory_usage(self) -> Dict[str, float]:
        """Estimate memory usage."""
        usage = {"ram_mb": 0.0, "vram_mb": 0.0}
        if self._model_path and os.path.exists(self._model_path):
            size_mb = os.path.getsize(self._model_path) / (1024 * 1024)
            if self._gpu_layers > 0:
                usage["vram_mb"] = size_mb * 0.8
            usage["ram_mb"] = size_mb * (0.3 if self._gpu_layers > 0 else 1.0)
        return usage

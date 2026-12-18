"""
EdgeMind NPU - OpenVINO Engine
Inference engine using OpenVINO GenAI with Intel NPU / GPU / CPU support.

Compared to the first release this engine
  * no longer compiles the model twice (read_model + compile_model *and* an
    LLMPipeline) - only the GenAI pipeline is created,
  * tries devices in order (requested -> NPU -> GPU -> CPU) so a model that
    cannot be compiled for the NPU still runs on the GPU/CPU,
  * streams tokens as they are produced (the old code collected the whole
    answer first and only then "streamed" it),
  * supports cancelling a running generation.
"""

import logging
import os
import queue
import threading
import time
from pathlib import Path
from typing import Dict, Generator, List, Optional

from src.ai_engine.base import (
    BaseEngine, EngineState, EngineStatus, EngineError,
    GenerationConfig, GenerationResult,
    build_chat_prompt, detect_chat_template, stop_sequences_for,
)
from src.config import CACHE_DIR

logger = logging.getLogger(__name__)

_DONE = object()          # sentinel: generation thread finished


def resolve_model_dir(model_path: str) -> Optional[Path]:
    """Return the folder holding an OpenVINO IR model, or None."""
    path = Path(model_path)
    if path.is_dir():
        folder = path
    elif path.suffix.lower() in (".xml", ".bin"):
        folder = path.parent
    else:
        return None
    return folder if (folder / "openvino_model.xml").exists() or \
        any(folder.glob("*.xml")) else None


class OpenVINOEngine(BaseEngine):
    """
    Inference engine powered by OpenVINO GenAI.
    Supports NPU (Intel AI Boost), GPU (Intel iGPU/Arc) and CPU devices.
    """

    def __init__(self):
        super().__init__()
        self._core = None
        self._device = "CPU"
        self._model_path = ""
        self._pipeline = None
        self._openvino_available = False
        self._backend_name = "openvino"
        self._chat_template = "chatml"
        self._check_openvino()

    def _check_openvino(self):
        try:
            import openvino as ov
            self._core = ov.Core()
            self._openvino_available = True
            logger.info(f"OpenVINO available. Devices: {self._core.available_devices}")
        except ImportError:
            logger.warning("OpenVINO is not installed (pip install openvino)")
        except Exception as e:
            logger.warning(f"OpenVINO check failed: {e}")

    # ── device selection ─────────────────────────────────────────

    def _device_order(self, preferred: str) -> List[str]:
        """Devices to try, best first, limited to what is actually present."""
        available = []
        if self._core is not None:
            try:
                available = [d.upper() for d in self._core.available_devices]
            except Exception:
                available = []

        def has(dev: str) -> bool:
            return any(a == dev or a.startswith(dev + ".") for a in available)

        pref = (preferred or "AUTO").upper()
        order: List[str] = []
        if pref in ("NPU", "GPU", "CPU") and has(pref):
            order.append(pref)
        for dev in ("NPU", "GPU", "CPU"):
            if dev not in order and has(dev):
                order.append(dev)
        if "CPU" not in order:
            order.append("CPU")
        return order

    # ── loading ──────────────────────────────────────────────────

    def load_model(self, model_path: str, model_id: str = "",
                   device: str = "AUTO", context_length: int = 4096,
                   **kwargs) -> bool:
        """Load an OpenVINO IR model folder with OpenVINO GenAI."""
        self._last_error = ""
        if not self._openvino_available:
            self._last_error = "OpenVINO is not installed (pip install openvino openvino-genai)."
            self._state = EngineState.ERROR
            return False

        model_dir = resolve_model_dir(model_path)
        if model_dir is None:
            self._last_error = f"Not an OpenVINO model folder: {model_path}"
            logger.error(self._last_error)
            self._state = EngineState.ERROR
            return False

        try:
            import openvino_genai as ov_genai
        except ImportError:
            self._last_error = "openvino-genai is not installed (pip install openvino-genai)."
            logger.error(self._last_error)
            self._state = EngineState.ERROR
            return False

        self._state = EngineState.LOADING
        self._model_id = model_id
        self._model_name = model_dir.name
        self._model_path = str(model_dir)
        self._context_length = int(context_length)
        self._chat_template = detect_chat_template(
            model_id=model_id, model_name=self._model_name
        )

        cache_dir = CACHE_DIR / "openvino_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)

        errors = []
        start = time.time()
        for dev in self._device_order(device):
            pipeline = self._try_create_pipeline(ov_genai, model_dir, dev, cache_dir, errors)
            if pipeline is not None:
                self._pipeline = pipeline
                self._device = dev
                self._load_time_ms = (time.time() - start) * 1000
                self._state = EngineState.READY
                logger.info(
                    f"OpenVINO model loaded: {model_id} on {dev} "
                    f"({self._load_time_ms:.0f}ms)"
                )
                return True

        self._last_error = "Failed to load model on any device: " + "; ".join(errors)
        logger.error(self._last_error)
        self._pipeline = None
        self._state = EngineState.ERROR
        return False

    def _try_create_pipeline(self, ov_genai, model_dir: Path, device: str,
                             cache_dir: Path, errors: List[str]):
        """Create an LLMPipeline on one device (None on failure)."""
        attempts = []
        if device == "NPU":
            attempts.append({"MAX_PROMPT_LEN": max(1024, min(self._context_length, 4096)),
                             "CACHE_DIR": str(cache_dir)})
            attempts.append({"CACHE_DIR": str(cache_dir)})
        else:
            attempts.append({"CACHE_DIR": str(cache_dir)})
        attempts.append({})   # always finish with no extra properties

        last = None
        for props in attempts:
            try:
                return ov_genai.LLMPipeline(str(model_dir), device, **props)
            except Exception as e:      # property unsupported / compile failure
                last = e
                logger.debug(f"LLMPipeline({device}, {list(props)}) failed: {e}")
        errors.append(f"{device}: {last}")
        logger.warning(f"Could not load on {device}: {last}")
        return None

    # ── generation ───────────────────────────────────────────────

    def count_tokens(self, text: str) -> int:
        return super().count_tokens(text)

    def _make_genai_config(self, config: GenerationConfig, max_tokens: int):
        from openvino_genai import GenerationConfig as OVGenConfig

        gen = OVGenConfig()
        gen.max_new_tokens = int(max_tokens)
        temperature = max(config.temperature, 0.0)
        if temperature > 0:
            gen.do_sample = True
            gen.temperature = temperature
            gen.top_p = config.top_p
            gen.top_k = config.top_k
        else:
            gen.do_sample = False
        gen.repetition_penalty = config.repeat_penalty
        # We build the chat prompt ourselves; stop newer GenAI versions from
        # applying the chat template a second time.
        if hasattr(gen, "apply_chat_template"):
            gen.apply_chat_template = False
        try:
            gen.stop_strings = set(stop_sequences_for(self._chat_template))
            gen.include_stop_str_in_output = False
        except Exception:
            pass
        return gen

    def _prepare(self, messages, config: GenerationConfig):
        prompt = build_chat_prompt(messages, self._chat_template)
        room = self._context_length - self.count_tokens(prompt) - 16
        if room < 16:
            raise EngineError(
                "The conversation is too long for the model's context window. "
                "Start a new chat or raise 'Context Length' in Settings."
            )
        return prompt, min(config.max_tokens, room)

    def generate(self, messages: List[Dict[str, str]],
                 config: Optional[GenerationConfig] = None) -> GenerationResult:
        if not self.is_ready or self._pipeline is None:
            raise EngineError("Model not loaded.")
        config = config or GenerationConfig()
        start = time.time()
        text = "".join(self.generate_stream(messages, config))
        elapsed = (time.time() - start) * 1000
        tokens = self.count_tokens(text)
        return GenerationResult(
            text=text,
            tokens_generated=tokens,
            tokens_per_second=(tokens / (elapsed / 1000)) if elapsed > 0 else 0,
            total_time_ms=elapsed,
            finish_reason="stopped" if self._stop_event.is_set() else "stop",
            backend_used=self._backend_name,
            device_used=self._device,
            model_id=self._model_id,
        )

    def generate_stream(self, messages: List[Dict[str, str]],
                        config: Optional[GenerationConfig] = None
                        ) -> Generator[str, None, None]:
        """Yield text chunks while the pipeline is still generating."""
        if not self.is_ready or self._pipeline is None:
            raise EngineError("Model not loaded.")
        config = config or GenerationConfig()

        if not self._gen_lock.acquire(timeout=10):
            raise EngineError("The model is busy with another request.")
        self._stop_event.clear()
        self._state = EngineState.GENERATING
        worker: Optional[threading.Thread] = None
        try:
            prompt, max_tokens = self._prepare(messages, config)
            gen_config = self._make_genai_config(config, max_tokens)
            out: "queue.Queue" = queue.Queue()
            failure: List[BaseException] = []

            try:
                from openvino_genai import StreamingStatus
                running, cancel = StreamingStatus.RUNNING, StreamingStatus.STOP
                # STOP finishes gracefully and keeps the text produced so far;
                # fall back to CANCEL on builds that only know that name.
                if not hasattr(StreamingStatus, "STOP"):
                    cancel = StreamingStatus.CANCEL
            except Exception:           # older GenAI: callback returns bool
                running, cancel = False, True

            def streamer(subword: str):
                out.put(subword)
                return cancel if self._stop_event.is_set() else running

            def run():
                try:
                    self._pipeline.generate(prompt, gen_config, streamer)
                except BaseException as e:      # noqa: BLE001 - re-raised below
                    failure.append(e)
                finally:
                    out.put(_DONE)

            worker = threading.Thread(target=run, name="ov-generate", daemon=True)
            worker.start()

            while True:
                try:
                    item = out.get(timeout=0.2)
                except queue.Empty:
                    if self._stop_event.is_set() and not worker.is_alive():
                        break
                    continue
                if item is _DONE:
                    break
                yield item

            if failure and not self._stop_event.is_set():
                raise EngineError(f"Generation failed: {failure[0]}") from failure[0]

        except EngineError:
            raise
        except GeneratorExit:
            self._stop_event.set()          # consumer went away: stop the pipeline
            raise
        except Exception as e:
            logger.error(f"OpenVINO generation error: {e}", exc_info=True)
            raise EngineError(f"Generation failed: {e}") from e
        finally:
            if worker is not None:
                worker.join(timeout=15)
            if self._state == EngineState.GENERATING:
                self._state = EngineState.READY
            self._gen_lock.release()

    # ── lifecycle ────────────────────────────────────────────────

    def unload_model(self):
        self.stop_generation()
        if self._gen_lock.acquire(timeout=15):
            try:
                self._pipeline = None
                import gc
                gc.collect()
            finally:
                self._gen_lock.release()
        else:
            logger.warning("Unload requested while busy; dropping reference only")
            self._pipeline = None
        self._model_path = ""
        self._state = EngineState.UNLOADED
        self._model_id = ""
        self._model_name = ""
        logger.info("OpenVINO model unloaded")

    def get_status(self) -> EngineStatus:
        return EngineStatus(
            state=self._state,
            model_id=self._model_id,
            model_name=self._model_name,
            backend=self._backend_name,
            device=self._device,
            error_message=self._last_error,
        )

    def get_memory_usage(self) -> Dict[str, float]:
        usage = {"ram_mb": 0.0, "vram_mb": 0.0}
        if self._model_path:
            folder = Path(self._model_path)
            try:
                size_mb = sum(f.stat().st_size for f in folder.glob("*.bin")) / (1024 * 1024)
            except OSError:
                size_mb = 0.0
            if self._device == "NPU":
                usage["npu_mb"] = size_mb
            elif self._device == "GPU":
                usage["vram_mb"] = size_mb
            else:
                usage["ram_mb"] = size_mb
        return usage

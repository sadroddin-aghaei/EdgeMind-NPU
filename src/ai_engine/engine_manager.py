"""
EdgeMind NPU - Engine Manager
Manages the AI inference engines and selects the best backend for a model.
"""

import logging
import os
import threading
from pathlib import Path
from typing import Callable, Dict, Generator, List, Optional

from src.ai_engine.base import (
    BaseEngine, EngineError, GenerationConfig, GenerationResult, trim_messages,
)
from src.ai_engine.llama_engine import LlamaCppEngine
from src.ai_engine.openvino_engine import OpenVINOEngine, resolve_model_dir
from src.utils.hardware import HardwareDetector
from src.utils.settings import SettingsManager

logger = logging.getLogger(__name__)

# Values stored in settings.ai.selected_backend
DEVICE_CHOICES = ("auto", "npu", "gpu", "cpu")


def normalize_device_choice(value: str) -> str:
    """Settings written by v1.0 used 'llamacpp' / 'openvino' here."""
    value = (value or "auto").lower()
    return value if value in DEVICE_CHOICES else "auto"


class EngineManager:
    """Central manager for AI inference engines."""

    _instance: Optional['EngineManager'] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._hardware = HardwareDetector()
        self._settings = SettingsManager()
        self._active_engine: Optional[BaseEngine] = None
        self._active_backend: str = ""
        self._active_model_id: str = ""
        self._lock = threading.RLock()
        self._last_error: str = ""
        self._on_status_change: Optional[Callable] = None

    # ── properties ───────────────────────────────────────────────

    @property
    def hardware(self) -> HardwareDetector:
        return self._hardware

    @property
    def is_model_loaded(self) -> bool:
        engine = self._active_engine
        return engine is not None and engine.is_loaded

    @property
    def active_model_id(self) -> str:
        return self._active_model_id

    @property
    def last_error(self) -> str:
        return self._last_error

    def set_callbacks(self, on_status=None, on_token=None, on_complete=None):
        if on_status:
            self._on_status_change = on_status

    def get_available_backends(self) -> List[str]:
        return [b.value for b in self._hardware.get_available_backends()]

    # ── loading ──────────────────────────────────────────────────

    def load_model(self, model_path: str, model_id: str = "",
                   backend: str = "auto", **kwargs) -> bool:
        """Load a model. Blocking - call from a worker thread.

        `backend` may be a device preference ("auto", "npu", "gpu", "cpu") or
        an engine name ("llamacpp", "openvino"). The engine is always chosen
        from the model *format*, so a GGUF file can never be sent to OpenVINO.
        """
        with self._lock:
            self._last_error = ""
            if self._active_engine is not None:
                self._unload_current()

            engine_kind = self._select_best_backend(model_path)
            if engine_kind == "unsupported":
                self._last_error = f"Unsupported model format: {model_path}"
                logger.error(self._last_error)
                self._notify_status("error", self._last_error)
                return False

            device = normalize_device_choice(
                backend if backend in DEVICE_CHOICES
                else self._settings.settings.ai.selected_backend
            )
            engine: BaseEngine = (
                OpenVINOEngine() if engine_kind == "openvino" else LlamaCppEngine()
            )
            load_kwargs = self._prepare_load_kwargs(engine_kind, device, **kwargs)

            self._notify_status("loading", f"Loading model ({engine_kind})...")
            success = engine.load_model(model_path, model_id, **load_kwargs)

            if success:
                self._active_engine = engine
                self._active_backend = engine_kind
                self._active_model_id = model_id
                self._notify_status("ready", f"Model loaded: {model_id}")
                logger.info(f"Model loaded successfully: {model_id} ({engine_kind})")
            else:
                self._last_error = engine.last_error or "Failed to load model"
                self._notify_status("error", self._last_error)
            return success

    def unload_model(self):
        with self._lock:
            self._unload_current()

    # ── generation ───────────────────────────────────────────────

    def _build_config(self, config: Optional[GenerationConfig], stream: bool) -> GenerationConfig:
        if config is not None:
            return config
        ai = self._settings.settings.ai
        return GenerationConfig(
            temperature=ai.temperature, top_p=ai.top_p, top_k=ai.top_k,
            max_tokens=ai.max_tokens, repeat_penalty=ai.repeat_penalty,
            stream=stream,
        )

    def _fit_messages(self, engine: BaseEngine, messages: List[Dict[str, str]],
                      config: GenerationConfig) -> List[Dict[str, str]]:
        """Trim the history so prompt + answer fit the context window."""
        reserve = min(config.max_tokens, max(256, engine.context_length // 3))
        budget = engine.context_length - reserve - 32
        return trim_messages(messages, budget, engine.count_tokens)

    def generate(self, messages: List[Dict[str, str]],
                 config: Optional[GenerationConfig] = None,
                 streaming: bool = True) -> GenerationResult:
        engine = self._active_engine
        if engine is None or not engine.is_loaded:
            raise EngineError("No model loaded. Please load a model first.")
        config = self._build_config(config, streaming)
        return engine.generate(self._fit_messages(engine, messages, config), config)

    def generate_stream(self, messages: List[Dict[str, str]],
                        config: Optional[GenerationConfig] = None
                        ) -> Generator[str, None, None]:
        """Yield tokens. Raises EngineError on failure (never yields error
        text, so errors cannot end up stored as assistant messages)."""
        engine = self._active_engine
        if engine is None or not engine.is_loaded:
            raise EngineError("No model loaded. Please load a model first.")
        config = self._build_config(config, True)
        fitted = self._fit_messages(engine, messages, config)

        self._notify_status("generating", "Generating response...")
        try:
            yield from engine.generate_stream(fitted, config)
        except EngineError as e:
            self._notify_status("error", str(e))
            raise
        finally:
            self._notify_status("ready", "Ready")

    def stop_generation(self):
        engine = self._active_engine
        if engine is not None:
            try:
                engine.stop_generation()
            except Exception as e:
                logger.debug(f"Engine stop request failed: {e}")

    # ── status ───────────────────────────────────────────────────

    def get_status(self) -> Dict:
        engine = self._active_engine
        if engine is not None:
            status = engine.get_status()
            return {
                "model_loaded": self.is_model_loaded,
                "model_id": self._active_model_id,
                "backend": self._active_backend,
                "state": status.state.value,
                "device": status.device,
                "memory": engine.get_memory_usage(),
            }
        return {"model_loaded": False, "model_id": "", "backend": "",
                "state": "unloaded", "device": "", "memory": {}}

    def get_memory_usage(self) -> Dict[str, float]:
        engine = self._active_engine
        return engine.get_memory_usage() if engine else {"ram_mb": 0.0, "vram_mb": 0.0}

    # ── internals ────────────────────────────────────────────────

    def _unload_current(self):
        engine = self._active_engine
        self._active_engine = None
        self._active_backend = ""
        self._active_model_id = ""
        if engine is not None:
            try:
                engine.unload_model()
            except Exception as e:
                logger.error(f"Error while unloading model: {e}")

    def _select_best_backend(self, model_path: str) -> str:
        """Pick the engine from the model format."""
        path = Path(model_path)
        if path.is_file() and path.suffix.lower() == ".gguf":
            return "llamacpp"
        if resolve_model_dir(model_path) is not None:
            return "openvino"
        return "unsupported"

    def detect_model_backend(self, model_path: str) -> str:
        return self._select_best_backend(model_path)

    def _prepare_load_kwargs(self, engine_kind: str, device: str, **kwargs) -> dict:
        ai = self._settings.settings.ai
        if engine_kind == "llamacpp":
            if device == "cpu":
                layers = 0
            elif device == "gpu":
                layers = self._hardware.get_recommended_gpu_layers()
            else:
                layers = kwargs.get("gpu_layers", ai.gpu_layers)
            return {
                "n_threads": ai.threads,
                "context_length": ai.context_length,
                "n_batch": ai.batch_size,
                "gpu_layers": layers,
            }
        return {
            "device": {"npu": "NPU", "gpu": "GPU", "cpu": "CPU"}.get(device, "AUTO"),
            "context_length": ai.context_length,
        }

    def _notify_status(self, state: str, message: str):
        if self._on_status_change:
            try:
                self._on_status_change(state, message)
            except Exception as e:
                logger.error(f"Status callback error: {e}")

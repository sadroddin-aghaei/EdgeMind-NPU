"""
EdgeMind NPU - Settings Management
Persistent application settings with JSON storage.
"""

import json
import logging
import os
import threading
from dataclasses import dataclass, field, asdict, fields, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Optional, Callable, Dict

from src.config import APP_DATA_DIR, APP_VERSION, MODELS_DIR

logger = logging.getLogger(__name__)


class Theme(Enum):
    """Available colour themes."""
    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"
    OLED = "oled"      # pure-black background for OLED panels


class Language(Enum):
    FA = "fa"  # فارسی
    EN = "en"  # English


THEME_VALUES = [t.value for t in Theme]
LANGUAGE_VALUES = [l.value for l in Language]


@dataclass
class AISettings:
    """AI model settings."""
    temperature: float = 0.7
    top_p: float = 0.9
    top_k: int = 40
    max_tokens: int = 2048
    repeat_penalty: float = 1.1
    context_length: int = 4096
    gpu_layers: int = 0
    threads: int = 4
    batch_size: int = 512
    system_prompt: str = ""
    selected_model_id: str = ""
    selected_backend: str = "auto"      # device preference: auto | npu | gpu | cpu
    auto_load_last_model: bool = True


@dataclass
class UISettings:
    """UI appearance settings."""
    theme: str = "system"
    language: str = "fa"
    font_size: int = 14
    sidebar_width: int = 288
    rtl_mode: bool = True          # derived from the language, kept for compatibility
    show_timestamps: bool = True
    show_token_count: bool = False
    streaming_enabled: bool = True
    check_updates: bool = True


@dataclass
class StorageSettings:
    """Storage and data settings."""
    models_dir: str = ""
    max_storage_gb: float = 20.0
    auto_cleanup: bool = True
    export_format: str = "json"


@dataclass
class AppSettings:
    """Complete application settings."""
    ai: AISettings = field(default_factory=AISettings)
    ui: UISettings = field(default_factory=UISettings)
    storage: StorageSettings = field(default_factory=StorageSettings)
    first_run: bool = True
    version: str = APP_VERSION


def _load_dataclass(cls, data: Optional[dict]):
    """Build a dataclass from a dict, ignoring unknown keys and keeping
    defaults for missing or wrongly-typed values. This makes settings files
    written by older (or newer) versions load safely."""
    obj = cls()
    if not isinstance(data, dict):
        return obj
    for f in fields(cls):
        if f.name not in data:
            continue
        value = data[f.name]
        default = getattr(obj, f.name)
        # bool is a subclass of int, so check it first
        if isinstance(default, bool):
            if isinstance(value, bool):
                setattr(obj, f.name, value)
        elif isinstance(default, int):
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                setattr(obj, f.name, int(value))
        elif isinstance(default, float):
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                setattr(obj, f.name, float(value))
        elif isinstance(default, str):
            if isinstance(value, str):
                setattr(obj, f.name, value)
    return obj


class SettingsManager:
    """Manages application settings with persistence."""

    _instance: Optional['SettingsManager'] = None

    def __new__(cls):
        if cls._instance is None:
            inst = super().__new__(cls)
            inst._settings = None
            inst._listeners = []
            inst._lock = threading.RLock()
            cls._instance = inst
        return cls._instance

    @property
    def settings(self) -> AppSettings:
        if self._settings is None:
            self.load()
        return self._settings

    @property
    def settings_file(self) -> Path:
        return APP_DATA_DIR / "settings.json"

    # ── persistence ──────────────────────────────────────────────

    def load(self) -> AppSettings:
        """Load settings from disk."""
        with self._lock:
            try:
                if self.settings_file.exists():
                    with open(self.settings_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    self._settings = self._from_dict(data)
                    logger.info("Settings loaded successfully")
                else:
                    self._settings = AppSettings()
                    self.save(notify=False)
                    logger.info("Default settings created")
            except Exception as e:
                logger.error(f"Error loading settings: {e}")
                self._settings = AppSettings()
            self._normalize()
            return self._settings

    def save(self, notify: bool = True):
        """Save settings to disk (atomic write so a crash cannot corrupt it)."""
        with self._lock:
            try:
                if self._settings is None:
                    self.load()
                self._normalize()
                data = self._to_dict(self._settings)
                self.settings_file.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.settings_file.with_suffix(".json.tmp")
                with open(tmp, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                os.replace(tmp, self.settings_file)
                logger.info("Settings saved successfully")
            except Exception as e:
                logger.error(f"Error saving settings: {e}")
                return
        if notify:
            self._notify_listeners()

    def _normalize(self):
        """Clamp/repair values so the rest of the app can trust them."""
        s = self._settings
        if s is None:
            return
        if s.ui.theme not in THEME_VALUES:
            s.ui.theme = Theme.SYSTEM.value
        if s.ui.language not in LANGUAGE_VALUES:
            s.ui.language = Language.FA.value
        s.ui.rtl_mode = s.ui.language == Language.FA.value
        s.ui.font_size = max(10, min(24, s.ui.font_size))
        s.ai.temperature = max(0.0, min(2.0, s.ai.temperature))
        s.ai.top_p = max(0.0, min(1.0, s.ai.top_p))
        s.ai.top_k = max(1, s.ai.top_k)
        s.ai.max_tokens = max(16, s.ai.max_tokens)
        s.ai.context_length = max(512, s.ai.context_length)
        s.ai.threads = max(1, s.ai.threads)
        s.ai.batch_size = max(32, s.ai.batch_size)
        s.version = APP_VERSION

    # ── updates ──────────────────────────────────────────────────

    def update(self, **kwargs):
        """Update top-level settings and save."""
        for key, value in kwargs.items():
            if hasattr(self.settings, key):
                setattr(self.settings, key, value)
        self.save()

    def update_ai(self, **kwargs):
        for key, value in kwargs.items():
            if hasattr(self.settings.ai, key):
                setattr(self.settings.ai, key, value)
        self.save()

    def update_ui(self, **kwargs):
        for key, value in kwargs.items():
            if hasattr(self.settings.ui, key):
                setattr(self.settings.ui, key, value)
        self.save()

    def update_storage(self, **kwargs):
        for key, value in kwargs.items():
            if hasattr(self.settings.storage, key):
                setattr(self.settings.storage, key, value)
        self.save()

    def on_change(self, callback: Callable):
        """Register a callback for settings changes."""
        self._listeners.append(callback)

    def _notify_listeners(self):
        for callback in list(self._listeners):
            try:
                callback(self._settings)
            except Exception as e:
                logger.error(f"Settings listener error: {e}")

    def reset(self):
        """Reset all settings to defaults."""
        with self._lock:
            self._settings = AppSettings()
        self.save()

    def reset_ai(self):
        """Reset AI settings to defaults."""
        self.settings.ai = AISettings()
        self.save()

    # ── (de)serialisation ────────────────────────────────────────

    @staticmethod
    def _from_dict(data: dict) -> AppSettings:
        settings = AppSettings()
        if not isinstance(data, dict):
            return settings
        settings.ai = _load_dataclass(AISettings, data.get('ai'))
        settings.ui = _load_dataclass(UISettings, data.get('ui'))
        settings.storage = _load_dataclass(StorageSettings, data.get('storage'))
        first_run = data.get('first_run', True)
        settings.first_run = first_run if isinstance(first_run, bool) else True
        return settings

    @staticmethod
    def _to_dict(settings: AppSettings) -> dict:
        return {
            'ai': asdict(settings.ai),
            'ui': asdict(settings.ui),
            'storage': asdict(settings.storage),
            'first_run': settings.first_run,
            'version': settings.version,
        }


def get_models_dir() -> Path:
    """Directory where models are stored.

    Honours the user's 'Models Directory' setting (which previously was
    shown in the UI but never used) and falls back to the default folder.
    """
    custom = SettingsManager().settings.storage.models_dir.strip()
    if custom:
        try:
            path = Path(custom)
            path.mkdir(parents=True, exist_ok=True)
            return path
        except OSError as e:
            logger.warning(f"Custom models dir unusable ({e}); using default")
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    return MODELS_DIR

"""
EdgeMind NPU - Model Manager
Manages model lifecycle: discovery, metadata, loading, and cleanup.
"""

import logging
from datetime import datetime
from typing import Optional, List, Dict, Callable

from src.config import AVAILABLE_MODELS
from src.database.db_manager import DatabaseManager
from src.model_manager.downloader import ModelDownloader
from src.ai_engine.engine_manager import EngineManager
from src.utils.settings import SettingsManager

logger = logging.getLogger(__name__)


class ModelManager:
    """
    High-level model management.
    Coordinates downloading, metadata tracking, and model loading.
    """

    _instance: Optional['ModelManager'] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True

        self._db = DatabaseManager()
        self._downloader = ModelDownloader()
        self._engine = EngineManager()
        self._downloader.subscribe(on_complete=self._record_download)

    @property
    def downloader(self) -> ModelDownloader:
        return self._downloader

    def get_available_models(self) -> List[Dict]:
        """Get all available models with their status."""
        models = []
        downloaded_ids = self._downloader.get_downloaded_models()

        for model_id, info in AVAILABLE_MODELS.items():
            model_data = {
                "id": model_id,
                **info,
                "is_downloaded": model_id in downloaded_ids,
                "download_path": self._downloader.get_model_path(model_id),
                "file_size": self._downloader.get_model_size(model_id),
            }
            models.append(model_data)

        return models

    def get_model_info(self, model_id: str) -> Optional[Dict]:
        """Get detailed info for a specific model."""
        if model_id not in AVAILABLE_MODELS:
            return None

        info = AVAILABLE_MODELS[model_id]
        path = self._downloader.get_model_path(model_id)

        return {
            "id": model_id,
            **info,
            "is_downloaded": path is not None,
            "download_path": path,
            "file_size": self._downloader.get_model_size(model_id),
        }

    def download_model(self, model_id: str) -> bool:
        """Start downloading a model in the background. Returns True if started.

        Progress and completion are delivered to listeners registered with
        `subscribe()` (the downloader supports several at once)."""
        return self._downloader.download_model(model_id)

    def subscribe(self, on_progress=None, on_complete=None) -> int:
        """Listen to download events. `on_complete(model_id, ok, message)`.
        Metadata is recorded here so it does not depend on any window being
        open when the download finishes."""
        return self._downloader.subscribe(on_progress, on_complete)

    def unsubscribe(self, token: int):
        self._downloader.unsubscribe(token)

    def _record_download(self, model_id: str, ok: bool, message: str):
        if not ok:
            return
        try:
            info = AVAILABLE_MODELS.get(model_id, {})
            self._db.save_model_metadata(
                model_id,
                name=info.get("name", model_id),
                family=info.get("family", ""),
                file_path=self._downloader.get_model_path(model_id) or "",
                file_size_bytes=self._downloader.get_model_size(model_id),
                format_type=info.get("format", "gguf"),
                status="available",
                is_downloaded=True,
                context_length=info.get("context_length", 4096),
            )
        except Exception as e:
            logger.error(f"Could not record model metadata: {e}")

    def cancel_download(self):
        """Cancel the current download."""
        self._downloader.cancel_download()

    def load_model(self, model_id: str, backend: str = "auto",
                   **kwargs) -> bool:
        """
        Load a model for inference.
        
        Args:
            model_id: Model identifier
            backend: Backend to use
            **kwargs: Additional parameters
            
        Returns:
            True if model loaded successfully
        """
        path = self._downloader.get_model_path(model_id)
        if not path:
            logger.error(f"Model not downloaded: {model_id}")
            return False

        info = AVAILABLE_MODELS.get(model_id, {})
        kwargs.setdefault("context_length", min(
            info.get("context_length", 4096),
            SettingsManager().settings.ai.context_length))
        success = self._engine.load_model(
            model_path=path,
            model_id=model_id,
            backend=backend,
            **kwargs,
        )

        if success:
            # Update last used timestamp
            self._db.save_model_metadata(
                model_id,
                last_used=datetime.now(),
                backend_used=backend,
            )

        return success

    @property
    def last_error(self) -> str:
        return self._engine.last_error

    def unload_model(self):
        """Unload the current model."""
        self._engine.unload_model()

    def delete_model(self, model_id: str) -> bool:
        """Delete a downloaded model."""
        # Unload if currently loaded
        if self._engine.active_model_id == model_id:
            self._engine.unload_model()

        return self._downloader.delete_model(model_id)

    def get_current_model(self) -> Optional[Dict]:
        """Get info about the currently loaded model."""
        status = self._engine.get_status()
        if not status["model_loaded"]:
            return None
        return self.get_model_info(status["model_id"])

    def get_storage_usage(self) -> Dict:
        """Get storage usage information."""
        total_size = 0
        model_sizes = {}

        for model_id in AVAILABLE_MODELS:
            size = self._downloader.get_model_size(model_id)
            if size > 0:
                model_sizes[model_id] = size
                total_size += size

        return {
            "total_bytes": total_size,
            "total_human": self._human_size(total_size),
            "model_sizes": {
                k: self._human_size(v) for k, v in model_sizes.items()
            },
        }

    @staticmethod
    def _human_size(size_bytes: int) -> str:
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size_bytes < 1024:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.1f} TB"

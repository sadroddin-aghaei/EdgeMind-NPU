"""
EdgeMind NPU - Model Downloader
Downloads models from Hugging Face with progress, resume and retries.

* "gguf" models   -> one file, run by llama.cpp
* "openvino" models -> a whole repo folder (IR + tokenizer files), run by
                       OpenVINO GenAI on NPU / GPU / CPU
"""

import json
import logging
import os
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import requests

from src.config import AVAILABLE_MODELS
from src.utils.settings import get_models_dir

logger = logging.getLogger(__name__)

HF_BASE = "https://huggingface.co"
COMPLETE_MARKER = ".edgemind-complete"
CHUNK_SIZE = 1024 * 256
MAX_RETRIES = 4
_SKIP_SUFFIXES = (".md", ".gitattributes")


@dataclass
class DownloadProgress:
    """Download progress information."""
    model_id: str = ""
    bytes_downloaded: int = 0
    total_bytes: int = 0
    speed_bps: float = 0.0
    percent: float = 0.0
    status: str = "idle"
    error: str = ""
    elapsed_seconds: float = 0.0
    current_file: str = ""

    @property
    def speed_human(self) -> str:
        if self.speed_bps < 1024:
            return f"{self.speed_bps:.0f} B/s"
        if self.speed_bps < 1024 * 1024:
            return f"{self.speed_bps / 1024:.1f} KB/s"
        return f"{self.speed_bps / (1024 * 1024):.1f} MB/s"

    @property
    def downloaded_human(self) -> str:
        return self._human_size(self.bytes_downloaded)

    @property
    def total_human(self) -> str:
        return self._human_size(self.total_bytes)

    @property
    def eta_seconds(self) -> float:
        if self.speed_bps <= 0 or self.total_bytes <= 0:
            return 0.0
        return max(0.0, (self.total_bytes - self.bytes_downloaded) / self.speed_bps)

    @staticmethod
    def _human_size(size: float) -> str:
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"


class _Cancelled(Exception):
    pass


class ModelDownloader:
    """Downloads model files with progress tracking.

    Any number of listeners can subscribe; the Model Manager window
    subscribes while it is open and unsubscribes when it closes, so closing
    the window can no longer leave callbacks pointing at deleted widgets.
    """

    def __init__(self):
        self._download_thread: Optional[threading.Thread] = None
        self._cancel_event = threading.Event()
        self._progress = DownloadProgress()
        self._lock = threading.Lock()
        self._listeners: Dict[int, Tuple[Optional[Callable], Optional[Callable]]] = {}
        self._next_token = 1
        self._last_emit = 0.0

    # ── state ────────────────────────────────────────────────────

    @property
    def is_downloading(self) -> bool:
        return self._download_thread is not None and self._download_thread.is_alive()

    @property
    def progress(self) -> DownloadProgress:
        with self._lock:
            return DownloadProgress(**self._progress.__dict__)

    @property
    def current_model_id(self) -> str:
        return self._progress.model_id if self.is_downloading else ""

    def subscribe(self, on_progress: Optional[Callable] = None,
                  on_complete: Optional[Callable] = None) -> int:
        """Register listeners. on_progress(progress); on_complete(model_id, ok, msg)."""
        with self._lock:
            token = self._next_token
            self._next_token += 1
            self._listeners[token] = (on_progress, on_complete)
            return token

    def unsubscribe(self, token: int):
        with self._lock:
            self._listeners.pop(token, None)

    def _emit_progress(self, force: bool = False):
        now = time.monotonic()
        if not force and now - self._last_emit < 0.1:
            return
        self._last_emit = now
        snapshot = self.progress
        with self._lock:
            listeners = list(self._listeners.values())
        for on_progress, _ in listeners:
            if on_progress:
                try:
                    on_progress(snapshot)
                except Exception as e:
                    logger.error(f"Progress callback error: {e}")

    def _emit_complete(self, model_id: str, ok: bool, message: str):
        with self._lock:
            listeners = list(self._listeners.values())
        for _, on_complete in listeners:
            if on_complete:
                try:
                    on_complete(model_id, ok, message)
                except Exception as e:
                    logger.error(f"Complete callback error: {e}")

    def _update_progress(self, model_id: str, force: bool = False, **kwargs):
        with self._lock:
            self._progress.model_id = model_id
            for key, value in kwargs.items():
                if hasattr(self._progress, key):
                    setattr(self._progress, key, value)
        self._emit_progress(force=force or "status" in kwargs)

    # ── public API ───────────────────────────────────────────────

    def download_model(self, model_id: str) -> bool:
        if self.is_downloading:
            logger.warning("A download is already in progress")
            return False
        if model_id not in AVAILABLE_MODELS:
            logger.error(f"Unknown model: {model_id}")
            return False

        self._cancel_event.clear()
        with self._lock:
            self._progress = DownloadProgress(model_id=model_id, status="connecting")
        self._download_thread = threading.Thread(
            target=self._download_worker, args=(model_id,),
            name=f"download-{model_id}", daemon=True,
        )
        self._download_thread.start()
        return True

    def cancel_download(self):
        self._cancel_event.set()
        with self._lock:
            if self._progress.status in ("downloading", "connecting"):
                self._progress.status = "cancelling"

    # ── worker ───────────────────────────────────────────────────

    def _download_worker(self, model_id: str):
        info = AVAILABLE_MODELS[model_id]
        model_dir = get_models_dir() / model_id
        try:
            model_dir.mkdir(parents=True, exist_ok=True)
            if self.get_model_path(model_id):
                self._update_progress(model_id, status="completed", percent=100.0, force=True)
                self._emit_complete(model_id, True, "Model already downloaded")
                return

            files = self._plan_files(info)
            total = sum(size for _, _, size in files)
            self._check_disk_space(model_dir, total)

            self._update_progress(model_id, status="downloading", total_bytes=total,
                                  bytes_downloaded=0, percent=0.0, force=True)
            started = time.time()
            done_bytes = 0
            for name, url, size in files:
                if self._cancel_event.is_set():
                    raise _Cancelled()
                dest = model_dir / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                done_bytes = self._download_file(
                    model_id, url, dest, size, done_bytes, total, started)

            self._update_progress(model_id, status="verifying", percent=100.0, force=True)
            if info.get("format") == "openvino" and not (model_dir / "openvino_model.xml").exists():
                raise RuntimeError("Download finished but openvino_model.xml is missing")
            (model_dir / COMPLETE_MARKER).write_text(
                json.dumps({"model_id": model_id, "files": [f[0] for f in files]}),
                encoding="utf-8")

            self._update_progress(model_id, status="completed", percent=100.0, force=True)
            logger.info(f"Model downloaded: {model_id} -> {model_dir}")
            self._emit_complete(model_id, True, "Download complete")

        except _Cancelled:
            self._update_progress(model_id, status="cancelled", force=True)
            self._emit_complete(model_id, False, "Download cancelled")
        except requests.exceptions.HTTPError as e:
            code = e.response.status_code if e.response is not None else 0
            if code == 404:
                msg = (f"File not found on Hugging Face "
                       f"({info['huggingface_id']}). The model repository may have moved.")
            elif code in (401, 403):
                msg = "Access denied by Hugging Face (the model may require a login)."
            else:
                msg = f"HTTP error {code}"
            self._fail(model_id, msg, e)
        except requests.exceptions.ConnectionError as e:
            self._fail(model_id, "Connection failed. Check your internet connection.", e)
        except requests.exceptions.Timeout as e:
            self._fail(model_id, "The connection timed out. Try again.", e)
        except OSError as e:
            self._fail(model_id, f"Disk error: {e}", e)
        except Exception as e:
            self._fail(model_id, f"Download failed: {e}", e)

    def _fail(self, model_id: str, message: str, exc: Exception):
        logger.error(f"Download error ({model_id}): {exc}")
        self._update_progress(model_id, status="error", error=message, force=True)
        self._emit_complete(model_id, False, message)

    # ── planning ─────────────────────────────────────────────────

    def _plan_files(self, info: dict) -> List[Tuple[str, str, int]]:
        """Return [(relative_name, url, size_bytes)] for a model."""
        repo = info["huggingface_id"]
        if info.get("format") == "openvino":
            api = f"{HF_BASE}/api/models/{repo}?blobs=true"
            resp = requests.get(api, timeout=30)
            resp.raise_for_status()
            siblings = resp.json().get("siblings", [])
            files = []
            for sib in siblings:
                name = sib.get("rfilename", "")
                if not name or name.endswith(_SKIP_SUFFIXES) or name.startswith("."):
                    continue
                files.append((name, f"{HF_BASE}/{repo}/resolve/main/{name}",
                              int(sib.get("size") or 0)))
            if not any(n == "openvino_model.xml" for n, _, _ in files):
                raise RuntimeError(f"{repo} does not look like an OpenVINO model")
            return files

        filename = info["filename"]
        url = f"{HF_BASE}/{repo}/resolve/main/{filename}"
        head = requests.head(url, allow_redirects=True, timeout=30)
        head.raise_for_status()
        size = int(head.headers.get("content-length") or 0)
        return [(filename, url, size)]

    @staticmethod
    def _check_disk_space(folder: Path, needed: int):
        if needed <= 0:
            return
        free = shutil.disk_usage(folder).free
        if free < needed * 1.05:
            raise OSError(
                f"Not enough free disk space: need {needed / 1e9:.1f} GB, "
                f"only {free / 1e9:.1f} GB available"
            )

    # ── single file with resume + retries ────────────────────────

    def _download_file(self, model_id: str, url: str, dest: Path, size: int,
                       done_before: int, total: int, started: float) -> int:
        """Download one file; returns the running byte total."""
        if dest.exists() and (size <= 0 or dest.stat().st_size == size):
            done = done_before + dest.stat().st_size
            self._update_progress(model_id, bytes_downloaded=done,
                                  percent=done / total * 100 if total else 0)
            return done

        part = dest.with_name(dest.name + ".part")
        attempt = 0
        while True:
            attempt += 1
            have = part.stat().st_size if part.exists() else 0
            if size > 0 and have > size:          # corrupt leftovers
                part.unlink()
                have = 0
            headers = {"Range": f"bytes={have}-"} if have else {}
            try:
                if size > 0 and have == size:
                    break                          # already complete
                with requests.get(url, stream=True, timeout=(15, 60),
                                  allow_redirects=True, headers=headers) as resp:
                    if resp.status_code == 416:    # nothing left to fetch
                        break
                    resp.raise_for_status()
                    resumed = have > 0 and resp.status_code == 206
                    if have and not resumed:
                        have = 0                   # server ignored Range: start over
                    mode = "ab" if resumed else "wb"
                    written = have
                    file_start = time.time()
                    start_written = have
                    with open(part, mode) as f:
                        for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
                            if self._cancel_event.is_set():
                                f.flush()
                                raise _Cancelled()
                            if not chunk:
                                continue
                            f.write(chunk)
                            written += len(chunk)
                            done = done_before + written
                            elapsed = max(time.time() - started, 1e-6)
                            speed = (written - start_written) / max(time.time() - file_start, 1e-6)
                            self._update_progress(
                                model_id,
                                bytes_downloaded=done,
                                total_bytes=total,
                                speed_bps=speed,
                                percent=done / total * 100 if total else 0.0,
                                elapsed_seconds=elapsed,
                                current_file=dest.name,
                            )
                break
            except (requests.exceptions.ChunkedEncodingError,
                    requests.exceptions.ReadTimeout,
                    requests.exceptions.ConnectionError) as e:
                if attempt >= MAX_RETRIES:
                    raise
                wait = min(2 ** attempt, 15)
                logger.warning(f"{dest.name}: {e}; retry {attempt}/{MAX_RETRIES} in {wait}s")
                for _ in range(wait * 5):
                    if self._cancel_event.is_set():
                        raise _Cancelled()
                    time.sleep(0.2)

        final_size = part.stat().st_size if part.exists() else 0
        if final_size == 0:
            if part.exists():
                part.unlink()
            raise RuntimeError(f"Downloaded file is empty: {dest.name}")
        if size > 0 and final_size != size:
            raise RuntimeError(
                f"Size mismatch for {dest.name}: expected {size}, got {final_size}")
        os.replace(part, dest)
        return done_before + final_size

    # ── queries ──────────────────────────────────────────────────

    def get_model_path(self, model_id: str) -> Optional[str]:
        """Path to load: the .gguf file, or the OpenVINO folder. None if the
        model is not (completely) downloaded."""
        info = AVAILABLE_MODELS.get(model_id)
        if not info:
            return None
        model_dir = get_models_dir() / model_id
        if info.get("format") == "openvino":
            ok = (model_dir / COMPLETE_MARKER).exists() and \
                 (model_dir / "openvino_model.xml").exists()
            return str(model_dir) if ok else None
        target = model_dir / info["filename"]
        return str(target) if target.exists() else None

    def is_partially_downloaded(self, model_id: str) -> bool:
        model_dir = get_models_dir() / model_id
        return model_dir.exists() and any(model_dir.rglob("*.part"))

    def get_downloaded_models(self) -> list:
        return [m for m in AVAILABLE_MODELS if self.get_model_path(m)]

    def get_model_size(self, model_id: str) -> int:
        path = self.get_model_path(model_id)
        if not path:
            return 0
        p = Path(path)
        if p.is_file():
            return p.stat().st_size
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())

    def delete_model(self, model_id: str) -> bool:
        model_dir = get_models_dir() / model_id
        if not model_dir.exists():
            return False
        if self.is_downloading and self._progress.model_id == model_id:
            return False
        try:
            shutil.rmtree(model_dir)
            logger.info(f"Model deleted: {model_id}")
            return True
        except Exception as e:
            logger.error(f"Error deleting model: {e}")
            return False

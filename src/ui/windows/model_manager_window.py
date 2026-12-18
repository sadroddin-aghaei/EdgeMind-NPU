"""
EdgeMind NPU - Model manager window
Browse, download (with progress / resume / cancel), select and delete models.

The window subscribes to the downloader while it is open and unsubscribes
when it closes, so downloads continue safely in the background and no
callback ever touches a destroyed widget.
"""

import logging
from typing import Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from src.ai_engine.engine_manager import EngineManager
from src.model_manager.downloader import DownloadProgress
from src.model_manager.manager import ModelManager
from src.ui.dialogs import confirm, info
from src.ui.i18n import tr

logger = logging.getLogger(__name__)


def _repolish(widget: QWidget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def _tag(text: str, kind: str = "") -> QLabel:
    label = QLabel(text)
    label.setObjectName("tag")
    if kind:
        label.setProperty("kind", kind)
    return label


class ModelCard(QFrame):
    download_clicked = Signal(str)
    cancel_clicked = Signal(str)
    use_clicked = Signal(str)
    delete_clicked = Signal(str)

    def __init__(self, data: dict, ram_gb: float, parent=None):
        super().__init__(parent)
        self.setObjectName("modelCard")
        self.model_id = data["id"]
        self._data = data
        self.setProperty("active", False)

        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        name = QLabel(data["name"])
        name.setObjectName("modelName")
        head.addWidget(name)
        if data.get("format") == "openvino":
            head.addWidget(_tag(tr("mm.tag_npu"), "npu"))
            head.addWidget(_tag("OpenVINO"))
        else:
            head.addWidget(_tag(tr("mm.tag_gguf")))
        head.addStretch(1)
        self._status_tag = _tag("")
        self._status_tag.hide()
        head.addWidget(self._status_tag)
        v.addLayout(head)

        desc = QLabel(data.get("description", ""))
        desc.setWordWrap(True)
        desc.setProperty("role", "secondary")
        v.addWidget(desc)

        stats = QHBoxLayout()
        stats.setSpacing(18)
        ctx = data.get("context_length", 4096)
        for text in (f"{tr('mm.size')}: {data.get('size_gb', 0):.1f} GB",
                     f"{tr('mm.ram')}: {data.get('memory_required_gb', 0):.0f} GB",
                     f"{tr('mm.context')}: {ctx // 1024}K"):
            s = QLabel(text)
            s.setObjectName("stat")
            stats.addWidget(s)
        stats.addStretch(1)
        v.addLayout(stats)

        need = data.get("memory_required_gb", 0)
        if ram_gb and need > ram_gb:
            warn = QLabel("⚠  " + tr("mm.low_ram", need=need, have=ram_gb))
            warn.setWordWrap(True)
            warn.setProperty("role", "caption")
            v.addWidget(warn)

        self._progress_box = QWidget()
        pl = QVBoxLayout(self._progress_box)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(6)
        self._bar = QProgressBar()
        self._bar.setRange(0, 1000)
        self._progress_text = QLabel("")
        self._progress_text.setProperty("role", "caption")
        pl.addWidget(self._bar)
        pl.addWidget(self._progress_text)
        self._progress_box.hide()
        v.addWidget(self._progress_box)

        row = QHBoxLayout()
        row.setSpacing(8)
        self._primary = QPushButton()
        self._primary.setProperty("variant", "primary")
        self._primary.setMinimumHeight(38)
        self._primary.setCursor(Qt.CursorShape.PointingHandCursor)
        self._secondary = QPushButton(tr("mm.delete"))
        self._secondary.setProperty("variant", "danger")
        self._secondary.setMinimumHeight(38)
        self._secondary.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self._primary)
        row.addWidget(self._secondary)
        row.addStretch(1)
        v.addLayout(row)

        self._secondary.clicked.connect(lambda: self.delete_clicked.emit(self.model_id))
        self._mode = ""
        self._primary.clicked.connect(self._on_primary)

    def _on_primary(self):
        if self._mode == "download":
            self.download_clicked.emit(self.model_id)
        elif self._mode == "cancel":
            self.cancel_clicked.emit(self.model_id)
        elif self._mode == "use":
            self.use_clicked.emit(self.model_id)

    def set_state(self, downloaded: bool, active: bool, downloading: bool,
                  busy_elsewhere: bool, partial: bool):
        self.setProperty("active", active)
        _repolish(self)
        self._progress_box.setVisible(downloading)
        self._status_tag.setVisible(downloaded or active)
        if active:
            self._status_tag.setText(tr("mm.active"))
            self._status_tag.setProperty("kind", "ok")
        elif downloaded:
            self._status_tag.setText(tr("mm.downloaded"))
            self._status_tag.setProperty("kind", "")
        _repolish(self._status_tag)

        self._secondary.setVisible(downloaded and not downloading)
        self._secondary.setEnabled(not active)
        self._primary.setProperty("variant", "primary")
        self._primary.setEnabled(True)

        if downloading:
            self._mode = "cancel"
            self._primary.setText(tr("mm.cancel"))
            self._primary.setProperty("variant", "")
        elif downloaded:
            self._mode = "use"
            self._primary.setText(tr("mm.active") if active else tr("mm.load"))
            self._primary.setEnabled(not active)
        else:
            self._mode = "download"
            self._primary.setText(tr("mm.partial") if partial else tr("mm.download"))
            self._primary.setEnabled(not busy_elsewhere)
        _repolish(self._primary)

    def update_progress(self, p: DownloadProgress):
        if p.status == "connecting":
            self._bar.setRange(0, 0)           # busy indicator
            self._progress_text.setText(tr("mm.connecting"))
            return
        if p.status == "verifying":
            self._progress_text.setText(tr("mm.verifying"))
            return
        self._bar.setRange(0, 1000)
        self._bar.setValue(int(p.percent * 10))
        eta = int(p.eta_seconds)
        eta_text = f" · {eta // 60}:{eta % 60:02d}" if eta > 0 else ""
        self._progress_text.setText(
            f"{p.downloaded_human} / {p.total_human}  ·  {p.speed_human}{eta_text}")


class ModelManagerWindow(QDialog):
    model_selected = Signal(str)
    # Thread-safe bridges: the downloader calls back from its worker thread
    _progress_sig = Signal(object)
    _complete_sig = Signal(str, bool, str)

    def __init__(self, parent=None, active_model_id: str = ""):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(tr("mm.title"))
        self.setMinimumSize(720, 620)
        self.resize(780, 720)
        self._mm = ModelManager()
        self._active = active_model_id
        self._cards: Dict[str, ModelCard] = {}
        self._token: Optional[int] = None

        hw = EngineManager().hardware
        self._ram_gb = hw.system_info.ram_total_gb if hw.is_detected else 0.0

        self._build()
        self._progress_sig.connect(self._on_progress)
        self._complete_sig.connect(self._on_complete)
        self._token = self._mm.subscribe(
            on_progress=lambda p: self._progress_sig.emit(p),
            on_complete=lambda mid, ok, msg: self._complete_sig.emit(mid, ok, msg))
        self._refresh()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head = QWidget()
        head.setObjectName("page")
        hl = QVBoxLayout(head)
        hl.setContentsMargins(28, 24, 28, 12)
        hl.setSpacing(4)
        title = QLabel(tr("mm.title"))
        title.setProperty("role", "title")
        sub = QLabel(tr("mm.subtitle"))
        sub.setProperty("role", "muted")
        hl.addWidget(title)
        hl.addWidget(sub)
        root.addWidget(head)

        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("page")
        self._list = QVBoxLayout(body)
        self._list.setContentsMargins(28, 8, 28, 24)
        self._list.setSpacing(14)

        for data in self._mm.get_available_models():
            card = ModelCard(data, self._ram_gb)
            card.download_clicked.connect(self._start_download)
            card.cancel_clicked.connect(lambda _id: self._mm.cancel_download())
            card.use_clicked.connect(self._use)
            card.delete_clicked.connect(self._delete)
            self._cards[data["id"]] = card
            self._list.addWidget(card)
        self._list.addStretch(1)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        footer = QFrame()
        footer.setObjectName("dialogFooter")
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(20, 12, 20, 12)
        fl.addStretch(1)
        close = QPushButton(tr("common.close"))
        close.clicked.connect(self.close)
        fl.addWidget(close)
        root.addWidget(footer)

    # ── state ────────────────────────────────────────────────────

    def _refresh(self):
        downloader = self._mm.downloader
        busy_id = downloader.current_model_id
        for model_id, card in self._cards.items():
            downloaded = downloader.get_model_path(model_id) is not None
            card.set_state(
                downloaded=downloaded,
                active=(model_id == self._active and downloaded),
                downloading=(model_id == busy_id),
                busy_elsewhere=bool(busy_id),
                partial=downloader.is_partially_downloaded(model_id),
            )
        if busy_id and busy_id in self._cards:
            self._cards[busy_id].update_progress(downloader.progress)

    # ── actions ──────────────────────────────────────────────────

    def _start_download(self, model_id: str):
        if self._mm.download_model(model_id):
            self._refresh()
            self._cards[model_id].update_progress(self._mm.downloader.progress)

    def _use(self, model_id: str):
        self.model_selected.emit(model_id)
        self.accept()

    def _delete(self, model_id: str):
        name = self._cards[model_id]._data["name"]
        if confirm(self, tr("mm.delete_title"), tr("mm.delete_text", name=name),
                   tr("common.delete"), danger=True):
            if not self._mm.delete_model(model_id):
                info(self, tr("common.error"), tr("common.error"), warning=True)
            self._refresh()

    # ── downloader events (UI thread) ────────────────────────────

    def _on_progress(self, p: DownloadProgress):
        card = self._cards.get(p.model_id)
        if card and p.status in ("downloading", "connecting", "verifying", "cancelling"):
            card.update_progress(p)

    def _on_complete(self, model_id: str, ok: bool, message: str):
        self._refresh()

    # ── lifecycle ────────────────────────────────────────────────

    def done(self, result):
        if self._token is not None:
            self._mm.unsubscribe(self._token)
            self._token = None
        super().done(result)

    def closeEvent(self, event):
        if self._token is not None:
            self._mm.unsubscribe(self._token)
            self._token = None
        super().closeEvent(event)

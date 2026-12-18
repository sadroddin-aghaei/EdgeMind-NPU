"""
EdgeMind NPU - Message composer
Rounded input card with auto-growing text field, file chips and a combined
send / stop button.
"""

import os
from pathlib import Path
from typing import List

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QKeyEvent, QTextOption
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QTextEdit, QVBoxLayout, QWidget,
)

from src.config import UI_CONFIG
from src.ui.i18n import tr
from src.ui.icons import icon
from src.ui.styles import ThemeManager
from src.utils.file_processor import FileProcessor, SUPPORTED_EXTENSIONS

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_FILES = 5


class GrowingTextEdit(QTextEdit):
    """Plain-text editor that grows with its content (1 to 8 lines)."""

    enter_pressed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("messageInput")
        self.setAcceptRichText(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        opt = self.document().defaultTextOption()
        opt.setTextDirection(Qt.LayoutDirection.LayoutDirectionAuto)   # Persian or English per line
        opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.document().setDefaultTextOption(opt)
        self.document().setDocumentMargin(4)
        self.textChanged.connect(self._fit)
        self._fit()

    def _line_height(self) -> int:
        return self.fontMetrics().lineSpacing()

    def _fit(self):
        doc_height = int(self.document().size().height())
        minimum = self._line_height() + 16
        maximum = self._line_height() * 8 + 16
        self.setFixedHeight(max(minimum, min(doc_height + 12, maximum)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            if not shift:
                self.enter_pressed.emit()
                return
        super().keyPressEvent(event)

    def insertFromMimeData(self, source):
        # Never paste formatting (colours/fonts from web pages) into the box
        if source.hasText():
            self.insertPlainText(source.text())


class AttachChip(QFrame):
    removed = Signal(str)

    def __init__(self, path: str, parent=None):
        super().__init__(parent)
        self.setObjectName("attachChip")
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self._path = path
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 4, 4)
        layout.setSpacing(6)
        file_icon = QLabel()
        file_icon.setPixmap(icon("file", str(ThemeManager().colors["text_2"]), 15).pixmap(15, 15))
        layout.addWidget(file_icon)
        name = Path(path).name
        label = QLabel(name if len(name) <= 26 else name[:23] + "…")
        label.setToolTip(name)
        label.setProperty("role", "secondary")
        layout.addWidget(label)
        btn = QPushButton()
        btn.setProperty("variant", "icon")
        btn.setFixedSize(22, 22)
        btn.setToolTip(tr("input.remove"))
        btn.setIcon(icon("x", str(ThemeManager().colors["text_2"]), 13))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda: self.removed.emit(self._path))
        layout.addWidget(btn)


class MessageInput(QWidget):
    """Composer. Emits send_requested(text, files) and stop_requested()."""

    send_requested = Signal(str, list)
    stop_requested = Signal()
    notice = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("composerHost")
        self._files: List[str] = []
        self._generating = False
        self._stopping = False
        self._enabled = True
        self._processor = FileProcessor()
        self._build()
        ThemeManager().theme_changed.connect(lambda _: self._refresh_icons())

    # ── UI ───────────────────────────────────────────────────────

    def _build(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(24, 6, 24, 14)
        outer.addStretch(1)

        self._card = QFrame()
        self._card.setObjectName("composer")
        self._card.setMaximumWidth(UI_CONFIG["message_max_width"])
        self._card.setMinimumWidth(320)
        v = QVBoxLayout(self._card)
        v.setContentsMargins(14, 10, 12, 10)
        v.setSpacing(4)

        self._chips_host = QWidget()
        self._chips_layout = QHBoxLayout(self._chips_host)
        self._chips_layout.setContentsMargins(0, 0, 0, 4)
        self._chips_layout.setSpacing(8)
        self._chips_layout.addStretch(1)
        self._chips_host.hide()
        v.addWidget(self._chips_host)

        self.text_edit = GrowingTextEdit()
        self.text_edit.installEventFilter(self)
        self.text_edit.textChanged.connect(self._update_buttons)
        self.text_edit.enter_pressed.connect(self._on_send)
        v.addWidget(self.text_edit)

        row = QHBoxLayout()
        row.setSpacing(6)
        self._attach = QPushButton()
        self._attach.setProperty("variant", "icon")
        self._attach.setFixedSize(36, 36)
        self._attach.setToolTip(tr("input.attach"))
        self._attach.setCursor(Qt.CursorShape.PointingHandCursor)
        self._attach.clicked.connect(self._on_attach)
        row.addWidget(self._attach)
        row.addStretch(1)

        self._send = QPushButton()
        self._send.setObjectName("sendBtn")
        self._send.setFixedSize(36, 36)
        self._send.setToolTip(tr("input.send"))
        self._send.setCursor(Qt.CursorShape.PointingHandCursor)
        self._send.clicked.connect(self._on_send)
        row.addWidget(self._send)

        self._stop = QPushButton()
        self._stop.setObjectName("stopBtn")
        self._stop.setFixedSize(36, 36)
        self._stop.setToolTip(tr("input.stop"))
        self._stop.setCursor(Qt.CursorShape.PointingHandCursor)
        self._stop.clicked.connect(self._on_stop)
        self._stop.hide()
        row.addWidget(self._stop)
        v.addLayout(row)

        outer.addWidget(self._card, 100)
        outer.addStretch(1)
        self._refresh_icons()
        self._apply_placeholder()
        self._update_buttons()

    def _refresh_icons(self):
        c = ThemeManager().colors
        self._attach.setIcon(icon("paperclip", str(c["text_2"]), 19))
        self._send.setIcon(icon("send", str(c["accent_text"]), 19, 2.6))
        self._stop.setIcon(icon("stop", str(c["bg"]), 16))

    def eventFilter(self, obj, event):
        if obj is self.text_edit and event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self._card.setProperty("focused", event.type() == QEvent.Type.FocusIn)
            self._card.style().unpolish(self._card)
            self._card.style().polish(self._card)
        return super().eventFilter(obj, event)

    # ── state ────────────────────────────────────────────────────

    def set_generating(self, generating: bool):
        self._generating = generating
        if not generating:
            self._stopping = False
        self._stop.setEnabled(True)
        self._stop.setToolTip(tr("input.stop"))
        self._update_buttons()

    def set_input_enabled(self, enabled: bool, placeholder_key: str = ""):
        """Enable typing. When disabled, `placeholder_key` explains why."""
        self._enabled = enabled
        self.text_edit.setReadOnly(not enabled)
        self._apply_placeholder(placeholder_key)
        self._update_buttons()

    def _apply_placeholder(self, key: str = ""):
        self.text_edit.setPlaceholderText(tr(key) if key else tr("input.placeholder"))

    def _update_buttons(self):
        has_content = bool(self.text_edit.toPlainText().strip()) or bool(self._files)
        self._send.setVisible(not self._generating)
        self._stop.setVisible(self._generating)
        self._send.setEnabled(self._enabled and has_content)
        self._attach.setEnabled(self._enabled and not self._generating)

    def focus_input(self):
        self.text_edit.setFocus()

    def set_text(self, text: str):
        self.text_edit.setPlainText(text)
        cursor = self.text_edit.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.text_edit.setTextCursor(cursor)
        self.text_edit.setFocus()

    # ── actions ──────────────────────────────────────────────────

    def _on_send(self):
        # Enter used to send even while a reply was generating, starting a
        # second concurrent generation. Guard against it here.
        if self._generating or not self._enabled:
            return
        text = self.text_edit.toPlainText().strip()
        if not text and not self._files:
            return
        files = list(self._files)
        self.text_edit.clear()
        self.clear_files()
        self.send_requested.emit(text, files)

    def _on_stop(self):
        if self._stopping:
            return
        self._stopping = True
        self._stop.setEnabled(False)
        self._stop.setToolTip(tr("input.stopping"))
        self.stop_requested.emit()

    def _on_attach(self):
        exts = " ".join(f"*{e}" for e in sorted(SUPPORTED_EXTENSIONS))
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("input.attach"), "",
            f"{tr('input.files_filter')} ({exts});;{tr('input.all_files')} (*)")
        self.add_files(paths)

    def add_files(self, paths: List[str]):
        for path in paths:
            name = os.path.basename(path)
            if path in self._files:
                continue
            if len(self._files) >= MAX_FILES:
                break
            if not self._processor.is_supported(path):
                self.notice.emit(tr("input.unsupported", name=name))
                continue
            try:
                if os.path.getsize(path) > MAX_FILE_BYTES:
                    self.notice.emit(tr("input.too_big", name=name))
                    continue
            except OSError:
                continue
            self._files.append(path)
            chip = AttachChip(path)
            chip.removed.connect(self._remove_file)
            self._chips_layout.insertWidget(self._chips_layout.count() - 1, chip)
        self._chips_host.setVisible(bool(self._files))
        self._update_buttons()

    def _remove_file(self, path: str):
        if path in self._files:
            self._files.remove(path)
        for i in range(self._chips_layout.count()):
            item = self._chips_layout.itemAt(i)
            w = item.widget() if item else None
            if isinstance(w, AttachChip) and w._path == path:
                self._chips_layout.removeWidget(w)
                w.deleteLater()
                break
        self._chips_host.setVisible(bool(self._files))
        self._update_buttons()

    def clear_files(self):
        for path in list(self._files):
            self._remove_file(path)

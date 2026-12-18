"""
EdgeMind NPU - Sidebar
Brand, new-chat button, search, date-grouped conversation list and footer.
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QSizePolicy, QStyle, QVBoxLayout, QWidget,
)

from src.config import BASE_DIR, UI_CONFIG
from src.ui.dialogs import ask_text, confirm
from src.ui.i18n import tr
from src.ui.icons import icon
from src.ui.styles import ThemeManager


def _repolish(widget: QWidget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class ElidedLabel(QLabel):
    """Label that shows "…" instead of growing the layout."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(10)

    def setText(self, text: str):
        self._full = text
        self.setToolTip(text)
        self.update()

    def text(self) -> str:
        return self._full

    def paintEvent(self, event):
        painter = QPainter(self)
        elided = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, self.width())
        align = QStyle.visualAlignment(self.layoutDirection(),
                                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.style().drawItemText(painter, self.rect(), int(align), self.palette(),
                                  self.isEnabled(), elided, self.foregroundRole())


class ConversationItem(QFrame):
    clicked = Signal(str)
    rename_requested = Signal(str)
    delete_requested = Signal(str)

    def __init__(self, conv_id: str, title: str, meta: str, active: bool, parent=None):
        super().__init__(parent)
        self.setObjectName("convItem")
        self.conv_id = conv_id
        self.setProperty("active", active)
        self.setProperty("hover", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(54)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 6, 6)
        layout.setSpacing(4)

        text_col = QVBoxLayout()
        text_col.setSpacing(1)
        self._title = ElidedLabel(title)
        self._title.setObjectName("convTitle")
        self._meta = ElidedLabel(meta)
        self._meta.setObjectName("convMeta")
        text_col.addWidget(self._title)
        text_col.addWidget(self._meta)
        layout.addLayout(text_col, 1)

        c = ThemeManager().colors
        self._rename = QPushButton()
        self._rename.setProperty("variant", "icon")
        self._rename.setFixedSize(28, 28)
        self._rename.setIcon(icon("edit", str(c["text_2"]), 15))
        self._rename.setToolTip(tr("common.rename"))
        self._rename.clicked.connect(lambda: self.rename_requested.emit(self.conv_id))
        self._delete = QPushButton()
        self._delete.setProperty("variant", "icon")
        self._delete.setFixedSize(28, 28)
        self._delete.setIcon(icon("trash", str(c["text_2"]), 15))
        self._delete.setToolTip(tr("common.delete"))
        self._delete.clicked.connect(lambda: self.delete_requested.emit(self.conv_id))
        for b in (self._rename, self._delete):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.hide()
            layout.addWidget(b)

    def enterEvent(self, event):
        self.setProperty("hover", True)
        _repolish(self)
        self._rename.show()
        self._delete.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setProperty("hover", False)
        _repolish(self)
        self._rename.hide()
        self._delete.hide()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.conv_id)
        super().mouseReleaseEvent(event)


class Sidebar(QFrame):
    new_chat_requested = Signal()
    conversation_selected = Signal(str)
    conversation_deleted = Signal(str)
    conversation_renamed = Signal(str, str)
    models_requested = Signal()
    settings_requested = Signal()
    theme_toggle_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setFixedWidth(UI_CONFIG["sidebar_width"])
        self._convs: List = []
        self._active_id: Optional[str] = None
        self._items: Dict[str, ConversationItem] = {}
        self._build()
        ThemeManager().theme_changed.connect(lambda _: self._refresh_icons())

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 16, 14, 0)
        root.setSpacing(12)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        mark = QLabel("E")
        mark.setObjectName("brandMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(32, 32)
        brand.addWidget(mark)
        name = QLabel("EdgeMind")
        name.setObjectName("brand")
        brand.addWidget(name)
        brand.addStretch(1)
        root.addLayout(brand)

        self._new_btn = QPushButton("  " + tr("sidebar.new_chat"))
        self._new_btn.setProperty("variant", "primary")
        self._new_btn.setMinimumHeight(42)
        self._new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_btn.clicked.connect(self.new_chat_requested)
        root.addWidget(self._new_btn)

        self._search = QLineEdit()
        self._search.setObjectName("searchInput")
        self._search.setPlaceholderText(tr("sidebar.search"))
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(lambda _: self._render())
        root.addWidget(self._search)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("convScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._host = QWidget()
        self._host.setObjectName("convHost")
        self._list = QVBoxLayout(self._host)
        self._list.setContentsMargins(0, 0, 0, 0)
        self._list.setSpacing(2)
        self._list.addStretch(1)
        self._scroll.setWidget(self._host)
        root.addWidget(self._scroll, 1)

        footer = QFrame()
        footer.setObjectName("sidebarFooter")
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(0, 10, 0, 12)
        fl.setSpacing(6)
        self._models_btn = self._footer_button(tr("sidebar.models"), self.models_requested)
        self._theme_btn = self._footer_button("", self.theme_toggle_requested)
        self._settings_btn = self._footer_button(tr("sidebar.settings"), self.settings_requested)
        fl.addWidget(self._models_btn, 1)
        fl.addWidget(self._theme_btn)
        fl.addWidget(self._settings_btn)
        root.addWidget(footer)
        self._theme_mode = "system"
        self._refresh_icons()

    def _footer_button(self, text: str, signal) -> QPushButton:
        b = QPushButton(("  " + text) if text else "")
        b.setProperty("variant", "ghost" if text else "icon")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setMinimumHeight(38)
        if not text:
            b.setFixedSize(38, 38)
        b.clicked.connect(signal)
        return b

    def _refresh_icons(self):
        c = ThemeManager().colors
        self._new_btn.setIcon(icon("plus", str(c["accent_text"]), 18, 2.4))
        self._models_btn.setIcon(icon("cube", str(c["text_2"]), 18))
        self._settings_btn.setIcon(icon("settings", str(c["text_2"]), 18))
        glyph = {"system": "monitor", "light": "sun", "dark": "moon", "oled": "oled"}[self._theme_mode]
        self._theme_btn.setIcon(icon(glyph, str(c["text_2"]), 18))
        for item in self._items.values():
            item._rename.setIcon(icon("edit", str(c["text_2"]), 15))
            item._delete.setIcon(icon("trash", str(c["text_2"]), 15))

    def set_theme_mode(self, mode: str, label: str):
        self._theme_mode = mode if mode in ("system", "light", "dark", "oled") else "system"
        self._theme_btn.setToolTip(label)
        self._refresh_icons()

    # ── data ─────────────────────────────────────────────────────

    def refresh(self, conversations: List, active_id: Optional[str] = None):
        self._convs = list(conversations)
        self._active_id = active_id
        self._render()

    def set_active(self, conv_id: Optional[str]):
        self._active_id = conv_id
        for cid, item in self._items.items():
            item.setProperty("active", cid == conv_id)
            _repolish(item)

    @staticmethod
    def _local_date(dt: datetime):
        if dt is None:
            return datetime.now().date()
        # timestamps are stored as naive UTC
        return dt.replace(tzinfo=timezone.utc).astimezone().date()

    def _render(self):
        while self._list.count() > 1:
            item = self._list.takeAt(0)
            w = item.widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._items.clear()

        query = self._search.text().strip().lower()
        convs = [c for c in self._convs if query in (c.title or "").lower()] if query else self._convs

        if not convs:
            empty = QLabel(tr("sidebar.no_results") if query else tr("sidebar.empty"))
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setProperty("role", "muted")
            empty.setContentsMargins(0, 30, 0, 0)
            self._list.insertWidget(0, empty)
            return

        today = datetime.now().date()
        groups = [("sidebar.today", []), ("sidebar.yesterday", []),
                  ("sidebar.week", []), ("sidebar.older", [])]
        for conv in convs:
            age = (today - self._local_date(conv.updated_at)).days
            idx = 0 if age <= 0 else 1 if age == 1 else 2 if age <= 7 else 3
            groups[idx][1].append(conv)

        position = 0
        for key, items in groups:
            if not items:
                continue
            label = QLabel(tr(key))
            label.setObjectName("sectionLabel")
            self._list.insertWidget(position, label)
            position += 1
            for conv in items:
                count = getattr(conv, "message_count", 0)
                widget = ConversationItem(
                    conv.id, conv.title or tr("sidebar.new_title"),
                    tr("sidebar.messages", n=count), conv.id == self._active_id)
                widget.clicked.connect(self.conversation_selected)
                widget.rename_requested.connect(self._rename)
                widget.delete_requested.connect(self._delete)
                self._list.insertWidget(position, widget)
                self._items[conv.id] = widget
                position += 1

    # ── actions ──────────────────────────────────────────────────

    def _title_of(self, conv_id: str) -> str:
        for c in self._convs:
            if c.id == conv_id:
                return c.title or ""
        return ""

    def _rename(self, conv_id: str):
        new = ask_text(self, tr("sidebar.rename_title"), tr("sidebar.rename_label"),
                       self._title_of(conv_id))
        if new and new.strip():
            self.conversation_renamed.emit(conv_id, new.strip())

    def _delete(self, conv_id: str):
        title = self._title_of(conv_id) or tr("sidebar.new_title")
        if confirm(self, tr("sidebar.delete_title"), tr("sidebar.delete_text", title=title),
                   tr("common.delete"), danger=True):
            self.conversation_deleted.emit(conv_id)

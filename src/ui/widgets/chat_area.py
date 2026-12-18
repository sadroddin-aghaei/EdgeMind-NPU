"""
EdgeMind NPU - Chat Area
Scrollable, centred conversation column plus the welcome screen.
"""

from typing import List, Optional

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QStackedLayout, QVBoxLayout, QWidget,
)

from src.config import BASE_DIR, UI_CONFIG
from src.ui.i18n import tr
from src.ui.widgets.chat_bubble import MessageWidget


def _repolish(widget: QWidget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class SuggestionCard(QFrame):
    clicked = Signal(str)

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setObjectName("suggestion")
        self._text = text
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(78)       # room for two wrapped lines
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        label = QLabel(text)
        label.setObjectName("suggestionText")
        label.setWordWrap(True)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(label)
        self.setProperty("hover", False)

    def enterEvent(self, event):
        self.setProperty("hover", True)
        _repolish(self)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setProperty("hover", False)
        _repolish(self)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self._text)
        super().mouseReleaseEvent(event)


class InfoCard(QFrame):
    def __init__(self, key: str, parent=None):
        super().__init__(parent)
        self.setObjectName("infoCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(2)
        self._key = QLabel(key)
        self._key.setObjectName("infoKey")
        self._val = QLabel("—")
        self._val.setObjectName("infoVal")
        self._val.setWordWrap(True)
        layout.addWidget(self._key)
        layout.addWidget(self._val)

    def set_value(self, text: str):
        self._val.setText(text)


class WelcomeView(QWidget):
    suggestion_clicked = Signal(str)
    choose_model_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.addStretch(1)

        col = QWidget()
        col.setMaximumWidth(760)
        cl = QVBoxLayout(col)
        cl.setSpacing(14)
        cl.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        logo = QLabel()
        logo.setObjectName("welcomeLogo")
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setFixedSize(68, 68)
        png = BASE_DIR / "icons" / "app.png"
        pix = QPixmap(str(png)) if png.exists() else QPixmap()
        if not pix.isNull():
            logo.setStyleSheet("background: transparent;")
            logo.setPixmap(pix.scaled(68, 68, Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation))
        else:
            logo.setText("E")
        cl.addWidget(logo, 0, Qt.AlignmentFlag.AlignHCenter)

        title = QLabel(tr("welcome.title"))
        title.setObjectName("welcomeTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setWordWrap(True)
        cl.addWidget(title)

        sub = QLabel(tr("welcome.sub"))
        sub.setObjectName("welcomeSub")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)
        cl.addWidget(sub)

        self._choose = QPushButton(tr("welcome.choose_model"))
        self._choose.setProperty("variant", "primary")
        self._choose.setMinimumHeight(42)
        self._choose.setCursor(Qt.CursorShape.PointingHandCursor)
        self._choose.clicked.connect(self.choose_model_clicked)
        cl.addWidget(self._choose, 0, Qt.AlignmentFlag.AlignHCenter)
        cl.addSpacing(8)

        grid = QGridLayout()
        grid.setSpacing(12)
        for i in range(4):
            card = SuggestionCard(tr(f"welcome.s{i + 1}"))
            card.clicked.connect(self.suggestion_clicked)
            grid.addWidget(card, i // 2, i % 2)
        cl.addLayout(grid)
        cl.addSpacing(6)

        info = QHBoxLayout()
        info.setSpacing(12)
        self._card_model = InfoCard(tr("welcome.card_model"))
        self._card_device = InfoCard(tr("welcome.card_device"))
        self._card_memory = InfoCard(tr("welcome.card_memory"))
        for card in (self._card_model, self._card_device, self._card_memory):
            info.addWidget(card, 1)
        cl.addLayout(info)

        outer.addWidget(col, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(2)

    def set_state(self, model_name: str, device: str, memory: str, loaded: bool):
        self._choose.setVisible(not loaded)
        self._card_model.set_value(model_name if loaded else tr("welcome.none"))
        self._card_device.set_value(device or "—")
        self._card_memory.set_value(memory or "—")


class ChatArea(QWidget):
    """Welcome screen and message list in a stacked layout."""

    suggestion_clicked = Signal(str)
    choose_model_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._messages: List[MessageWidget] = []
        self._stick_to_bottom = True

        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)

        self._welcome = WelcomeView()
        self._welcome.suggestion_clicked.connect(self.suggestion_clicked)
        self._welcome.choose_model_clicked.connect(self.choose_model_requested)
        self._stack.addWidget(self._welcome)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("chatScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        host.setObjectName("chatHost")
        hl = QHBoxLayout(host)
        hl.setContentsMargins(24, 12, 24, 20)
        hl.addStretch(1)
        self._column = QWidget()
        self._column.setMaximumWidth(UI_CONFIG["message_max_width"])
        self._column.setMinimumWidth(320)
        self._col_layout = QVBoxLayout(self._column)
        self._col_layout.setContentsMargins(0, 0, 0, 0)
        self._col_layout.setSpacing(6)
        self._col_layout.addStretch(1)
        hl.addWidget(self._column, 100)
        hl.addStretch(1)
        self._scroll.setWidget(host)
        self._stack.addWidget(self._scroll)

        bar = self._scroll.verticalScrollBar()
        bar.rangeChanged.connect(self._on_range_changed)
        bar.valueChanged.connect(self._on_value_changed)

    # ── API ──────────────────────────────────────────────────────

    def show_welcome(self, show: bool):
        self._stack.setCurrentWidget(self._welcome if show else self._scroll)

    def is_welcome(self) -> bool:
        return self._stack.currentWidget() is self._welcome

    def set_welcome_state(self, model_name: str, device: str, memory: str, loaded: bool):
        self._welcome.set_state(model_name, device, memory, loaded)

    def clear_messages(self):
        for w in self._messages:
            self._col_layout.removeWidget(w)
            w.hide()
            w.setParent(None)
            w.deleteLater()
        self._messages.clear()
        self._stick_to_bottom = True

    def add_message(self, role: str, content: str = "", timestamp=None,
                    attachments: Optional[list] = None, show_time: bool = True,
                    model_name: str = "") -> MessageWidget:
        widget = MessageWidget(role, content, timestamp, attachments, show_time, model_name)
        self._col_layout.insertWidget(self._col_layout.count() - 1, widget)
        self._messages.append(widget)
        widget.set_available_width(self._column.width() or 760)
        self.show_welcome(False)
        if role == "user":
            self._stick_to_bottom = True
        return widget

    def messages(self) -> List[MessageWidget]:
        return list(self._messages)

    def scroll_to_bottom(self):
        QTimer.singleShot(0, self._do_scroll)

    # ── scrolling behaviour ──────────────────────────────────────

    def _do_scroll(self):
        bar = self._scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _on_range_changed(self, _min, maximum):
        # Follow new content only while the reader is at the bottom; scrolling
        # up to read earlier text is no longer overridden by streaming tokens.
        if self._stick_to_bottom:
            self._scroll.verticalScrollBar().setValue(maximum)

    def _on_value_changed(self, value):
        bar = self._scroll.verticalScrollBar()
        self._stick_to_bottom = value >= bar.maximum() - 48

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = self._column.width()
        for w in self._messages:
            w.set_available_width(width)

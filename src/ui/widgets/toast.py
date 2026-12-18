"""
EdgeMind NPU - Toast
Small transient message shown at the bottom of a window (replaces modal
message boxes for non-critical information).
"""

from PySide6.QtCore import QTimer, Qt, QPropertyAnimation, QEasingCurve
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QGraphicsOpacityEffect, QWidget

from src.ui.styles import ThemeManager


class Toast(QFrame):
    """Floating message. Create once per window and call `show_message`."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._label = QLabel()
        self._label.setWordWrap(True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 11, 18, 11)
        layout.addWidget(self._label)
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self.hide()
        ThemeManager().theme_changed.connect(lambda _: self._restyle())
        self._restyle()

    def _restyle(self):
        c = ThemeManager().colors
        self.setStyleSheet(
            f"QFrame#toast {{ background-color: {c['text']}; border-radius: 14px; }}"
            f"QFrame#toast QLabel {{ color: {c['bg']}; font-weight: 600; }}"
        )

    def show_message(self, text: str, msec: int = 3200):
        self._label.setText(text)
        self.setMaximumWidth(min(520, max(240, self.parentWidget().width() - 60)))
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()
        self._anim.stop()
        self._anim.setStartValue(self._effect.opacity())
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start(msec)

    def _fade_out(self):
        self._anim.stop()
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.finished.connect(self._on_faded)
        self._anim.start()

    def _on_faded(self):
        try:
            self._anim.finished.disconnect(self._on_faded)
        except (TypeError, RuntimeError):
            pass
        if self._effect.opacity() < 0.05:
            self.hide()

    def _reposition(self):
        parent = self.parentWidget()
        if parent is None:
            return
        x = (parent.width() - self.width()) // 2
        y = parent.height() - self.height() - 96
        self.move(max(0, x), max(0, y))

    def reposition(self):
        if self.isVisible():
            self._reposition()

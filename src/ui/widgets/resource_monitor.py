"""
EdgeMind NPU - Status bar
Engine state on one side, live RAM / CPU usage on the other.
"""

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel

from src.ui.i18n import tr
from src.ui.styles import ThemeManager

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False


class ResourceMonitor(QFrame):
    """Slim bottom bar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("statusBar")
        self.setFixedHeight(30)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 0, 18, 0)
        layout.setSpacing(18)

        self._dot = QLabel("●")
        self._dot.setObjectName("statusChip")
        self._state = QLabel(tr("status.no_model"))
        self._state.setObjectName("statusChip")
        layout.addWidget(self._dot)
        layout.addWidget(self._state)
        layout.addStretch(1)

        self._ram = QLabel("")
        self._ram.setObjectName("statusChip")
        self._cpu = QLabel("")
        self._cpu.setObjectName("statusChip")
        layout.addWidget(self._ram)
        layout.addWidget(self._cpu)

        self._kind = "idle"
        self._apply_dot()
        ThemeManager().theme_changed.connect(lambda _: self._apply_dot())

        if PSUTIL_AVAILABLE:
            try:
                psutil.cpu_percent(interval=None)   # prime the counter
            except Exception:
                pass
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._update_stats)
        self._timer.start(2000)
        self._update_stats()

    def set_state(self, kind: str, text: str):
        """kind: idle | loading | ready | generating | error"""
        self._kind = kind
        self._state.setText(text)
        self._apply_dot()

    def _apply_dot(self):
        c = ThemeManager().colors
        color = {"ready": c["success"], "generating": c["accent"], "loading": c["warning"],
                 "error": c["danger"]}.get(self._kind, c["text_3"])
        self._dot.setStyleSheet(f"color: {color}; font-size: 9px;")

    def _update_stats(self):
        if not PSUTIL_AVAILABLE or not self.isVisible():
            return
        try:
            self._ram.setText(tr("status.ram", pct=psutil.virtual_memory().percent))
            self._cpu.setText(tr("status.cpu", pct=psutil.cpu_percent(interval=None)))
        except Exception:
            pass

"""
EdgeMind NPU - Settings window
Side navigation with pages: General, Model, Prompt, Storage, About.
Theme changes preview live and are reverted on Cancel.
"""

import os
import webbrowser
from typing import Dict

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
    QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPlainTextEdit, QPushButton, QScrollArea, QSlider, QSpinBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from src.config import (
    APP_AUTHOR, APP_DATA_DIR, APP_NAME, APP_VERSION, GITHUB_URL, SYSTEM_PROMPTS,
)
from src.ui.dialogs import confirm
from src.ui.i18n import tr
from src.ui.icons import icon
from src.ui.styles import ThemeManager, get_colors
from src.utils.settings import SettingsManager, get_models_dir

THEMES = ("system", "light", "dark", "oled")


class ThemeSwatch(QWidget):
    """Tiny painted preview of a theme (window, sidebar, bubbles)."""

    def __init__(self, resolved: str, split: bool = False, parent=None):
        super().__init__(parent)
        self._resolved = resolved
        self._split = split     # "system": half light / half dark
        self.setFixedHeight(74)

    def _paint_theme(self, p: QPainter, c, rect: QRectF):
        p.fillRect(rect, QColor(c["bg"]))
        side = QRectF(rect.x(), rect.y(), rect.width() * 0.28, rect.height())
        p.fillRect(side, QColor(c["surface"]))
        p.setBrush(QColor(c["accent"]))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(side.x() + 7, side.y() + 9, side.width() - 14, 7), 3, 3)
        x = side.right() + 9
        p.setBrush(QColor(c["user_bubble"]))
        p.drawRoundedRect(QRectF(rect.right() - 46, rect.y() + 10, 38, 11), 5, 5)
        p.setBrush(QColor(c["surface_3"]))
        p.drawRoundedRect(QRectF(x, rect.y() + 29, rect.width() * 0.45, 6), 3, 3)
        p.drawRoundedRect(QRectF(x, rect.y() + 40, rect.width() * 0.34, 6), 3, 3)
        p.setBrush(QColor(c["surface_2"]))
        p.drawRoundedRect(QRectF(x, rect.bottom() - 17, rect.right() - x - 8, 10), 5, 5)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 10, 10)
        p.setClipPath(path)
        rect = QRectF(self.rect())
        if self._split:
            half = rect.width() / 2
            p.save()
            p.setClipRect(QRectF(0, 0, half, rect.height()))
            self._paint_theme(p, get_colors("light"), rect)
            p.restore()
            p.save()
            p.setClipRect(QRectF(half, 0, half, rect.height()))
            self._paint_theme(p, get_colors("dark"), rect)
            p.restore()
        else:
            self._paint_theme(p, get_colors(self._resolved), rect)


class ThemeCard(QFrame):
    selected = Signal(str)

    def __init__(self, mode: str, label: str, parent=None):
        super().__init__(parent)
        self.mode = mode
        self.setObjectName("themeCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("selected", False)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(8)
        swatch = ThemeSwatch("dark" if mode == "system" else mode, split=(mode == "system"))
        swatch.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        v.addWidget(swatch)
        text = QLabel(label)
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        v.addWidget(text)

    def set_selected(self, value: bool):
        # Colours come from the global stylesheet ([selected="true"] rule),
        # so the cards follow theme changes automatically.
        self.setProperty("selected", value)
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.mode)
        super().mouseReleaseEvent(event)


def _page(title: str, hint: str = "") -> (QWidget, QVBoxLayout):
    """Scrollable settings page with a heading."""
    scroll = QScrollArea()
    scroll.setObjectName("pageScroll")
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    body = QWidget()
    body.setObjectName("page")
    lay = QVBoxLayout(body)
    lay.setContentsMargins(28, 24, 28, 24)
    lay.setSpacing(14)
    h = QLabel(title)
    h.setProperty("role", "title")
    lay.addWidget(h)
    if hint:
        sub = QLabel(hint)
        sub.setProperty("role", "muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)
    scroll.setWidget(body)
    return scroll, lay


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("role", "caption")
    label.setWordWrap(True)
    return label


class SettingsWindow(QDialog):
    """Application settings dialog."""

    settings_saved = Signal(bool)        # True when a UI reload is needed (language)
    update_check_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("st.title"))
        self.setMinimumSize(820, 600)
        self.resize(900, 660)
        self._sm = SettingsManager()
        self._theme = ThemeManager()
        self._orig_theme = self._sm.settings.ui.theme
        self._orig_font = self._sm.settings.ui.font_size
        self._chosen_theme = self._orig_theme
        self._saved = False
        self._build()
        self._load()

    # ── layout ───────────────────────────────────────────────────

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        body = QHBoxLayout()
        body.setSpacing(0)
        self._nav = QListWidget()
        self._nav.setObjectName("settingsNav")
        self._nav.setFixedWidth(210)
        self._nav.setFrameShape(QFrame.Shape.NoFrame)
        body.addWidget(self._nav)

        self._pages = QStackedWidget()
        body.addWidget(self._pages, 1)
        root.addLayout(body, 1)

        self._add_page("palette", tr("st.general"), self._page_general())
        self._add_page("cpu", tr("st.model"), self._page_model())
        self._add_page("message", tr("st.prompt"), self._page_prompt())
        self._add_page("folder", tr("st.storage"), self._page_storage())
        self._add_page("info", tr("st.about"), self._page_about())
        self._nav.currentRowChanged.connect(self._pages.setCurrentIndex)
        self._nav.setCurrentRow(0)

        footer = QFrame()
        footer.setObjectName("dialogFooter")
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(20, 12, 20, 12)
        reset = QPushButton(tr("st.reset"))
        reset.setProperty("variant", "ghost")
        reset.clicked.connect(self._reset)
        fl.addWidget(reset)
        fl.addStretch(1)
        cancel = QPushButton(tr("common.cancel"))
        cancel.clicked.connect(self.reject)
        save = QPushButton(tr("common.save"))
        save.setProperty("variant", "primary")
        save.setMinimumWidth(110)
        save.setDefault(True)
        save.clicked.connect(self._save)
        fl.addWidget(cancel)
        fl.addWidget(save)
        root.addWidget(footer)

    def _add_page(self, glyph: str, title: str, widget: QWidget):
        item = QListWidgetItem(icon(glyph, str(self._theme.colors["text_2"]), 18), "  " + title)
        self._nav.addItem(item)
        self._pages.addWidget(widget)

    def _form(self) -> QFormLayout:
        form = QFormLayout()
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(14)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignVCenter)
        return form

    # ── pages ────────────────────────────────────────────────────

    def _page_general(self) -> QWidget:
        page, lay = _page(tr("st.general"))

        lay.addWidget(self._section(tr("st.theme")))
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self._theme_cards: Dict[str, ThemeCard] = {}
        for mode in THEMES:
            card = ThemeCard(mode, tr(f"theme.{mode}"))
            card.selected.connect(self._on_theme_chosen)
            self._theme_cards[mode] = card
            cards.addWidget(card, 1)
        lay.addLayout(cards)
        lay.addWidget(_hint(tr("st.theme_hint")))

        form = self._form()
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("فارسی", "fa")
        self.lang_combo.addItem("English", "en")
        form.addRow(tr("st.language"), self.lang_combo)
        self.font_spin = QSpinBox()
        self.font_spin.setRange(10, 22)
        self.font_spin.setSuffix(" px")
        self.font_spin.valueChanged.connect(self._preview_font)
        form.addRow(tr("st.font_size"), self.font_spin)
        lay.addSpacing(6)
        lay.addLayout(form)
        lay.addWidget(_hint(tr("st.language_hint")))

        lay.addSpacing(8)
        self.timestamps_check = QCheckBox(tr("st.timestamps"))
        self.updates_check = QCheckBox(tr("st.check_updates"))
        self.autoload_check = QCheckBox(tr("st.auto_load"))
        for w in (self.timestamps_check, self.updates_check, self.autoload_check):
            lay.addWidget(w)
        lay.addStretch(1)
        return page

    def _page_model(self) -> QWidget:
        page, lay = _page(tr("st.model"))
        form = self._form()

        self.device_combo = QComboBox()
        self.device_combo.addItem(tr("st.device_auto"), "auto")
        self.device_combo.addItem("NPU", "npu")
        self.device_combo.addItem("GPU", "gpu")
        self.device_combo.addItem("CPU", "cpu")
        form.addRow(tr("st.device"), self.device_combo)
        lay.addLayout(form)
        lay.addWidget(_hint(tr("st.device_hint")))
        lay.addSpacing(6)

        form = self._form()
        # Temperature slider (0.0 - 2.0)
        temp_row = QHBoxLayout()
        self.temp_slider = QSlider(Qt.Orientation.Horizontal)
        self.temp_slider.setRange(0, 200)
        self.temp_value = QLabel("0.70")
        self.temp_value.setMinimumWidth(40)
        self.temp_slider.valueChanged.connect(lambda v: self.temp_value.setText(f"{v / 100:.2f}"))
        temp_row.addWidget(self.temp_slider, 1)
        temp_row.addWidget(self.temp_value)
        form.addRow(tr("st.temperature"), temp_row)

        self.top_p_spin = QDoubleSpinBox()
        self.top_p_spin.setRange(0.0, 1.0)
        self.top_p_spin.setSingleStep(0.05)
        self.top_p_spin.setDecimals(2)
        form.addRow(tr("st.top_p"), self.top_p_spin)
        self.top_k_spin = QSpinBox()
        self.top_k_spin.setRange(1, 200)
        form.addRow(tr("st.top_k"), self.top_k_spin)
        self.max_tokens_spin = QSpinBox()
        self.max_tokens_spin.setRange(16, 32768)
        self.max_tokens_spin.setSingleStep(128)
        form.addRow(tr("st.max_tokens"), self.max_tokens_spin)
        self.repeat_spin = QDoubleSpinBox()
        self.repeat_spin.setRange(1.0, 2.0)
        self.repeat_spin.setSingleStep(0.05)
        self.repeat_spin.setDecimals(2)
        form.addRow(tr("st.repeat_penalty"), self.repeat_spin)
        lay.addLayout(form)

        lay.addSpacing(10)
        form = self._form()
        self.context_spin = QSpinBox()
        self.context_spin.setRange(512, 131072)
        self.context_spin.setSingleStep(512)
        form.addRow(tr("st.context"), self.context_spin)
        self.threads_spin = QSpinBox()
        self.threads_spin.setRange(1, max(2, (os.cpu_count() or 8)))
        form.addRow(tr("st.threads"), self.threads_spin)
        self.batch_spin = QSpinBox()
        self.batch_spin.setRange(32, 4096)
        self.batch_spin.setSingleStep(32)
        form.addRow(tr("st.batch"), self.batch_spin)
        self.gpu_layers_spin = QSpinBox()
        self.gpu_layers_spin.setRange(0, 200)
        form.addRow(tr("st.gpu_layers"), self.gpu_layers_spin)
        lay.addLayout(form)
        lay.addWidget(_hint(tr("st.reload_note")))
        lay.addStretch(1)
        return page

    def _page_prompt(self) -> QWidget:
        page, lay = _page(tr("st.prompt"), tr("st.prompt_hint"))
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("st.preset")))
        self.preset_combo = QComboBox()
        self.preset_combo.addItem(tr("st.preset_custom"), "")
        for key in ("default", "coder", "writer", "analyst"):
            self.preset_combo.addItem(tr(f"st.preset_{key}"), key)
        row.addWidget(self.preset_combo, 1)
        lay.addLayout(row)
        # Multi-line editor (the old single-line field silently dropped
        # every newline of the preset prompts).
        self.prompt_edit = QPlainTextEdit()
        self.prompt_edit.setMinimumHeight(240)
        lay.addWidget(self.prompt_edit, 1)
        self.preset_combo.activated.connect(self._on_preset)
        return page

    def _page_storage(self) -> QWidget:
        page, lay = _page(tr("st.storage"))
        form = self._form()
        row = QHBoxLayout()
        self.models_dir_edit = QLineEdit()
        self.models_dir_edit.setPlaceholderText(str(get_models_dir()))
        browse = QPushButton(tr("common.browse"))
        browse.clicked.connect(self._browse_dir)
        row.addWidget(self.models_dir_edit, 1)
        row.addWidget(browse)
        form.addRow(tr("st.models_dir"), row)
        lay.addLayout(form)
        lay.addWidget(_hint(tr("st.models_dir_hint")))
        open_btn = QPushButton(tr("st.open_data"))
        open_btn.clicked.connect(self._open_data)
        lay.addWidget(open_btn, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addStretch(1)
        return page

    def _page_about(self) -> QWidget:
        page, lay = _page(tr("st.about"))
        title = QLabel(APP_NAME)
        title.setProperty("role", "h2")
        lay.addWidget(title)
        lay.addWidget(QLabel(tr("st.version", v=APP_VERSION)))
        body = QLabel(tr("about.body", author=APP_AUTHOR))
        body.setWordWrap(True)
        body.setProperty("role", "secondary")
        lay.addWidget(body)
        lay.addWidget(_hint(tr("st.privacy")))
        row = QHBoxLayout()
        self.update_btn = QPushButton(tr("st.check_now"))
        self.update_btn.clicked.connect(self.update_check_requested)
        gh = QPushButton(tr("st.github"))
        gh.clicked.connect(lambda: webbrowser.open(GITHUB_URL))
        row.addWidget(self.update_btn)
        row.addWidget(gh)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        return page

    @staticmethod
    def _section(text: str) -> QLabel:
        label = QLabel(text)
        label.setProperty("role", "h2")
        return label

    # ── load / save ──────────────────────────────────────────────

    def _load(self):
        s = self._sm.settings
        self.font_spin.blockSignals(True)       # no live preview while loading
        self._select_theme_card(s.ui.theme)
        self.lang_combo.setCurrentIndex(max(0, self.lang_combo.findData(s.ui.language)))
        self.font_spin.setValue(s.ui.font_size)
        self.font_spin.blockSignals(False)
        self.timestamps_check.setChecked(s.ui.show_timestamps)
        self.updates_check.setChecked(s.ui.check_updates)
        self.autoload_check.setChecked(s.ai.auto_load_last_model)

        from src.ai_engine.engine_manager import normalize_device_choice
        self.device_combo.setCurrentIndex(
            max(0, self.device_combo.findData(normalize_device_choice(s.ai.selected_backend))))
        self.temp_slider.setValue(int(round(s.ai.temperature * 100)))
        self.top_p_spin.setValue(s.ai.top_p)
        self.top_k_spin.setValue(s.ai.top_k)
        self.max_tokens_spin.setValue(s.ai.max_tokens)
        self.repeat_spin.setValue(s.ai.repeat_penalty)
        self.context_spin.setValue(s.ai.context_length)
        self.threads_spin.setValue(s.ai.threads)
        self.batch_spin.setValue(s.ai.batch_size)
        self.gpu_layers_spin.setValue(s.ai.gpu_layers)
        self.prompt_edit.setPlainText(s.ai.system_prompt)
        self.models_dir_edit.setText(s.storage.models_dir)
        for box in self.findChildren((QSpinBox, QDoubleSpinBox)):
            box.setMinimumWidth(150)
        for combo in self.findChildren(QComboBox):
            combo.setMinimumWidth(260)

    def _save(self):
        s = self._sm.settings
        language_changed = s.ui.language != self.lang_combo.currentData()

        s.ui.theme = self._chosen_theme
        s.ui.language = self.lang_combo.currentData()
        s.ui.font_size = self.font_spin.value()
        s.ui.show_timestamps = self.timestamps_check.isChecked()
        s.ui.check_updates = self.updates_check.isChecked()
        s.ai.auto_load_last_model = self.autoload_check.isChecked()

        s.ai.selected_backend = self.device_combo.currentData()
        s.ai.temperature = self.temp_slider.value() / 100
        s.ai.top_p = self.top_p_spin.value()
        s.ai.top_k = self.top_k_spin.value()
        s.ai.max_tokens = self.max_tokens_spin.value()
        s.ai.repeat_penalty = self.repeat_spin.value()
        s.ai.context_length = self.context_spin.value()
        s.ai.threads = self.threads_spin.value()
        s.ai.batch_size = self.batch_spin.value()
        s.ai.gpu_layers = self.gpu_layers_spin.value()
        s.ai.system_prompt = self.prompt_edit.toPlainText().strip()
        # The folder choice used to be shown but never saved.
        s.storage.models_dir = self.models_dir_edit.text().strip()

        self._sm.save()
        self._saved = True
        self.settings_saved.emit(language_changed)
        self.accept()

    def reject(self):
        if not self._saved:
            self._theme.apply(self._orig_theme, self._sm.settings.ui.language, self._orig_font)
        super().reject()

    def _reset(self):
        if not confirm(self, tr("st.reset_title"), tr("st.reset_text"), tr("st.reset"), danger=True):
            return
        language_before = self._sm.settings.ui.language
        self._sm.reset()
        self._saved = True
        self._load()
        self.settings_saved.emit(self._sm.settings.ui.language != language_before)
        self.accept()

    # ── interactions ─────────────────────────────────────────────

    def _select_theme_card(self, mode: str):
        self._chosen_theme = mode
        for m, card in self._theme_cards.items():
            card.set_selected(m == mode)

    def _on_theme_chosen(self, mode: str):
        self._select_theme_card(mode)
        # live preview
        self._theme.apply(mode, self._sm.settings.ui.language, self.font_spin.value())
        for card in self._theme_cards.values():
            card.set_selected(card.mode == mode)

    def _preview_font(self, value: int):
        self._theme.apply(self._chosen_theme, self._sm.settings.ui.language, value)

    def _on_preset(self, _index: int):
        key = self.preset_combo.currentData()
        if key:
            self.prompt_edit.setPlainText(SYSTEM_PROMPTS.get(key, ""))

    def _browse_dir(self):
        path = QFileDialog.getExistingDirectory(self, tr("st.models_dir"), self.models_dir_edit.text())
        if path:
            self.models_dir_edit.setText(path)

    @staticmethod
    def _open_data():
        try:
            os.startfile(str(APP_DATA_DIR))          # Windows
        except AttributeError:
            webbrowser.open(APP_DATA_DIR.as_uri())

    def set_update_status(self, text: str):
        self.update_btn.setText(text)

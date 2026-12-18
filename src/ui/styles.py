"""
EdgeMind NPU - Theme system
Design tokens + stylesheet generator for the Light, Dark and OLED themes,
plus a ThemeManager that applies a theme to the whole QApplication.

The stylesheet is written with `@token` placeholders (not f-strings) so the
QSS stays readable and does not need every brace escaped.
"""

import logging
import re
import sys
from pathlib import Path
from typing import Dict, Optional

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import (
    QColor, QFontDatabase, QGuiApplication, QPalette, QFont,
)
from PySide6.QtWidgets import QApplication, QStyleFactory, QWidget

from src.config import BASE_DIR, CACHE_DIR

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────
#  Design tokens
# ─────────────────────────────────────────────────────────────────

class Colors:
    """Colour palettes. Every theme defines exactly the same keys."""

    DARK = {
        "name": "dark",
        "is_dark": True,
        "bg": "#111318",
        "surface": "#171a21",
        "surface_2": "#1e222b",
        "surface_3": "#272c37",
        "border": "#282d38",
        "border_strong": "#3a4151",
        "text": "#e9ecf3",
        "text_2": "#a4acbc",
        "text_3": "#6f788a",
        "accent": "#7b8cff",
        "accent_hover": "#95a2ff",
        "accent_pressed": "#6575f0",
        "accent_text": "#ffffff",
        "accent_soft": "rgba(123, 140, 255, 0.16)",
        "user_bubble": "#262e52",
        "code_bg": "#0d0f14",
        "code_header": "#171a21",
        "success": "#3fd19a",
        "warning": "#f2b84b",
        "danger": "#ff6b6b",
        "npu": "#38d6c4",
        "scrollbar": "#343a48",
        "inline_code": "#262b36",
        "link": "#9aa7ff",
        "shadow": "rgba(0, 0, 0, 90)",
    }

    # True-black variant: saves power and avoids "smearing" on OLED panels.
    OLED = {
        "name": "oled",
        "is_dark": True,
        "bg": "#000000",
        "surface": "#07080a",
        "surface_2": "#0f1115",
        "surface_3": "#171a20",
        "border": "#1a1d24",
        "border_strong": "#2a2f3a",
        "text": "#f1f3f8",
        "text_2": "#a0a8b8",
        "text_3": "#677082",
        "accent": "#7b8cff",
        "accent_hover": "#95a2ff",
        "accent_pressed": "#6575f0",
        "accent_text": "#ffffff",
        "accent_soft": "rgba(123, 140, 255, 0.14)",
        "user_bubble": "#161c38",
        "code_bg": "#050608",
        "code_header": "#0b0d10",
        "success": "#3fd19a",
        "warning": "#f2b84b",
        "danger": "#ff6b6b",
        "npu": "#38d6c4",
        "scrollbar": "#2a2f3a",
        "inline_code": "#171a20",
        "link": "#9aa7ff",
        "shadow": "rgba(0, 0, 0, 120)",
    }

    LIGHT = {
        "name": "light",
        "is_dark": False,
        "bg": "#f4f5f9",
        "surface": "#ffffff",
        "surface_2": "#f0f2f7",
        "surface_3": "#e5e8f0",
        "border": "#e1e4ec",
        "border_strong": "#c9cedb",
        "text": "#171a22",
        "text_2": "#565f73",
        "text_3": "#8a93a6",
        "accent": "#5568f5",
        "accent_hover": "#4558e6",
        "accent_pressed": "#3647cc",
        "accent_text": "#ffffff",
        "accent_soft": "rgba(85, 104, 245, 0.12)",
        "user_bubble": "#e3e7ff",
        "code_bg": "#f3f5fa",
        "code_header": "#e9ecf4",
        "success": "#1f9d6b",
        "warning": "#c98a12",
        "danger": "#d64545",
        "npu": "#0f9d8f",
        "scrollbar": "#c4c9d6",
        "inline_code": "#e9ecf4",
        "link": "#4558e6",
        "shadow": "rgba(20, 30, 60, 40)",
    }

    BY_NAME = {"dark": DARK, "oled": OLED, "light": LIGHT}


def get_colors(resolved: str) -> Dict[str, object]:
    """Palette for a *resolved* theme name ('light' | 'dark' | 'oled')."""
    return Colors.BY_NAME.get(resolved, Colors.DARK)


# ─────────────────────────────────────────────────────────────────
#  Fonts
# ─────────────────────────────────────────────────────────────────

_FONTS_LOADED = False


def load_fonts():
    """Register the bundled Vazirmatn fonts (SIL OFL) for Persian text."""
    global _FONTS_LOADED
    if _FONTS_LOADED:
        return
    _FONTS_LOADED = True
    fonts_dir = BASE_DIR / "assets" / "fonts"
    if not fonts_dir.exists():
        return
    for ttf in sorted(fonts_dir.glob("*.ttf")):
        if QFontDatabase.addApplicationFont(str(ttf)) < 0:
            logger.warning(f"Could not load font: {ttf.name}")


def font_stack(language: str) -> str:
    """CSS font-family list. Persian uses Vazirmatn first; Latin text falls
    back to the Windows 11 system font."""
    if language == "fa":
        return "'Vazirmatn', 'Segoe UI Variable Text', 'Segoe UI', 'Tahoma', sans-serif"
    return "'Segoe UI Variable Text', 'Segoe UI', 'Vazirmatn', 'Tahoma', sans-serif"


MONO_STACK = "'Cascadia Code', 'Cascadia Mono', 'Consolas', 'Courier New', monospace"


# ─────────────────────────────────────────────────────────────────
#  Small SVG assets referenced from QSS (checkmark, chevrons)
# ─────────────────────────────────────────────────────────────────

_CHECK_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" '
    'fill="none" stroke="{c}" stroke-width="3.2" stroke-linecap="round" '
    'stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>'
)
_CHEVRON_DOWN_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" '
    'fill="none" stroke="{c}" stroke-width="2.6" stroke-linecap="round" '
    'stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>'
)
_CHEVRON_UP_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" '
    'fill="none" stroke="{c}" stroke-width="2.6" stroke-linecap="round" '
    'stroke-linejoin="round"><polyline points="18 15 12 9 6 15"/></svg>'
)


def _write_theme_assets(c: Dict[str, object]) -> Dict[str, str]:
    """Write the few SVGs the stylesheet needs and return their QSS urls."""
    out_dir = CACHE_DIR / "theme-assets" / str(c["name"])
    paths = {}
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        files = {
            "check": _CHECK_SVG.format(c=c["accent_text"]),
            "chevron_down": _CHEVRON_DOWN_SVG.format(c=c["text_2"]),
            "chevron_up": _CHEVRON_UP_SVG.format(c=c["text_2"]),
        }
        for name, svg in files.items():
            path = out_dir / f"{name}.svg"
            if not path.exists() or path.read_text(encoding="utf-8") != svg:
                path.write_text(svg, encoding="utf-8")
            paths[name] = "url(" + path.as_posix() + ")"
    except OSError as e:
        logger.warning(f"Could not write theme assets: {e}")
        for name in ("check", "chevron_down", "chevron_up"):
            paths[name] = "none"
    return paths


# ─────────────────────────────────────────────────────────────────
#  Stylesheet
# ─────────────────────────────────────────────────────────────────

_QSS = """
/* ── Base ───────────────────────────────────────────── */
QWidget {
    color: @text;
    font-family: @font;
    font-size: @fs;
}
QMainWindow, QDialog, QWidget#root, QWidget#page {
    background-color: @bg;
}
QLabel { background: transparent; }
QLabel#muted, QLabel[role="muted"] { color: @text_3; }
QLabel[role="secondary"] { color: @text_2; }
QLabel[role="title"] { font-size: @fs_xl; font-weight: 700; }
QLabel[role="h2"] { font-size: @fs_lg; font-weight: 600; }
QLabel[role="caption"] { color: @text_3; font-size: @fs_sm; }
QToolTip {
    background-color: @surface_2; color: @text;
    border: 1px solid @border_strong; border-radius: 8px; padding: 6px 10px;
}

/* ── Sidebar ────────────────────────────────────────── */
QFrame#sidebar {
    background-color: @surface;
    border: none;
    border-@sidebar_edge: 1px solid @border;
}
QLabel#brand { font-size: @fs_lg; font-weight: 700; }
QLabel#brandMark {
    background-color: @accent; color: @accent_text;
    border-radius: 10px; font-weight: 700;
}
QLineEdit#searchInput {
    background-color: @surface_2; border: 1px solid transparent;
    border-radius: 12px; padding: 9px 14px; font-size: @fs_sm;
}
QLineEdit#searchInput:focus { border: 1px solid @accent; background-color: @surface_2; }
QScrollArea#convScroll { background: transparent; border: none; }
QWidget#convHost { background: transparent; }
QLabel#sectionLabel {
    color: @text_3; font-size: @fs_xs; font-weight: 600; padding: 10px 14px 4px 14px;
}
QFrame#convItem { background: transparent; border: 1px solid transparent; border-radius: 12px; }
QFrame#convItem[hover="true"] { background-color: @surface_2; }
QFrame#convItem[active="true"] { background-color: @accent_soft; border: 1px solid transparent; }
QLabel#convTitle { font-size: @fs_sm; font-weight: 500; }
QLabel#convMeta { color: @text_3; font-size: @fs_xs; }
QFrame#sidebarFooter { background: transparent; border: none; border-top: 1px solid @border; }

/* ── Top bar / chat ─────────────────────────────────── */
QFrame#topBar { background-color: @bg; border: none; border-bottom: 1px solid @border; }
QPushButton#modelChip {
    background-color: @surface_2; border: 1px solid @border; border-radius: 16px;
    padding: 6px 14px; font-size: @fs_sm; font-weight: 500;
}
QPushButton#modelChip:hover { border: 1px solid @accent; }
QLabel#backendBadge {
    background-color: @accent_soft; color: @accent; border-radius: 10px;
    padding: 3px 10px; font-size: @fs_xs; font-weight: 600;
}
QLabel#backendBadge[kind="npu"] { background-color: rgba(56, 214, 196, 0.16); color: @npu; }
QScrollArea#chatScroll { background-color: @bg; border: none; }
QWidget#chatHost { background-color: @bg; }

/* ── Messages ───────────────────────────────────────── */
QFrame#userBubble { background-color: @user_bubble; border: none; border-radius: 18px; }
QFrame#assistantBlock { background: transparent; border: none; }
QLabel#avatar {
    background-color: @accent_soft; color: @accent; border-radius: 15px; font-weight: 700;
}
QLabel#avatarUser { background-color: @surface_3; color: @text_2; border-radius: 15px; }
QLabel#roleName { font-size: @fs_sm; font-weight: 600; }
QLabel#timestamp { color: @text_3; font-size: @fs_xs; }
QTextBrowser#md {
    background: transparent; border: none; padding: 0px; color: @text;
    selection-background-color: @accent; selection-color: @accent_text;
}
QFrame#codeBlock { background-color: @code_bg; border: 1px solid @border; border-radius: 12px; }
QFrame#codeHeader {
    background-color: @code_header; border: none; border-bottom: 1px solid @border;
    border-top-left-radius: 12px; border-top-right-radius: 12px;
}
QLabel#codeLang { color: @text_3; font-size: @fs_xs; font-weight: 600; }
QPlainTextEdit#codeView {
    background: transparent; border: none; color: @text; font-family: @mono;
    font-size: @fs_sm; selection-background-color: @accent; padding: 4px;
}
QLabel#typing { color: @text_3; font-size: @fs_sm; }

/* ── Composer ───────────────────────────────────────── */
QWidget#composerHost { background-color: @bg; }
QFrame#composer { background-color: @surface; border: 1px solid @border_strong; border-radius: 22px; }
QFrame#composer[focused="true"] { border: 1px solid @accent; }
QTextEdit#messageInput {
    background: transparent; border: none; color: @text; padding: 6px 8px;
    selection-background-color: @accent; selection-color: @accent_text;
}
QFrame#attachChip {
    background-color: @surface_2; border: 1px solid @border; border-radius: 12px;
}
QPushButton#sendBtn {
    background-color: @accent; color: @accent_text; border: none; border-radius: 18px;
}
QPushButton#sendBtn:hover { background-color: @accent_hover; }
QPushButton#sendBtn:pressed { background-color: @accent_pressed; }
QPushButton#sendBtn:disabled { background-color: @surface_3; }
QPushButton#stopBtn {
    background-color: @text; color: @bg; border: none; border-radius: 18px;
}
QPushButton#stopBtn:hover { background-color: @text_2; }

/* ── Status bar ─────────────────────────────────────── */
QFrame#statusBar { background-color: @bg; border: none; border-top: 1px solid @border; }
QLabel#statusChip { color: @text_3; font-size: @fs_xs; }
QLabel#statusChip[kind="ok"] { color: @success; }

/* ── Welcome ────────────────────────────────────────── */
QLabel#welcomeTitle { font-size: 30px; font-weight: 700; }
QLabel#welcomeSub { color: @text_2; font-size: @fs_lg; }
QLabel#welcomeLogo {
    background-color: @accent; color: @accent_text; border-radius: 22px;
    font-size: 26px; font-weight: 700;
}
QFrame#suggestion {
    background-color: @surface; border: 1px solid @border; border-radius: 16px;
}
QFrame#suggestion[hover="true"] { border: 1px solid @accent; background-color: @surface_2; }
QLabel#suggestionText { font-size: @fs_sm; color: @text; }
QFrame#infoCard { background-color: @surface; border: 1px solid @border; border-radius: 16px; }
QLabel#infoKey { color: @text_3; font-size: @fs_xs; }
QLabel#infoVal { font-size: @fs_sm; font-weight: 600; }

/* ── Buttons ────────────────────────────────────────── */
QPushButton {
    background-color: @surface_2; color: @text; border: 1px solid @border;
    border-radius: 10px; padding: 8px 16px; font-weight: 500;
}
QPushButton:hover { background-color: @surface_3; border: 1px solid @border_strong; }
QPushButton:pressed { background-color: @surface; }
QPushButton:disabled { color: @text_3; background-color: @surface; border: 1px solid @border; }
QPushButton[variant="primary"] {
    background-color: @accent; color: @accent_text; border: 1px solid @accent; font-weight: 600;
}
QPushButton[variant="primary"]:hover { background-color: @accent_hover; border: 1px solid @accent_hover; }
QPushButton[variant="primary"]:pressed { background-color: @accent_pressed; }
QPushButton[variant="primary"]:disabled {
    background-color: @surface_3; color: @text_3; border: 1px solid @surface_3;
}
QPushButton[variant="ghost"] { background: transparent; border: 1px solid transparent; }
QPushButton[variant="ghost"]:hover { background-color: @surface_2; border: 1px solid transparent; }
QPushButton[variant="danger"] {
    background: transparent; color: @danger; border: 1px solid @danger;
}
QPushButton[variant="danger"]:hover { background-color: @danger; color: #ffffff; }
QPushButton[variant="icon"] {
    background: transparent; border: none; border-radius: 10px; padding: 0px;
}
QPushButton[variant="icon"]:hover { background-color: @surface_2; }
QPushButton[variant="icon"]:pressed { background-color: @surface_3; }
QPushButton[variant="tiny"] {
    background: transparent; color: @text_2; border: 1px solid @border; border-radius: 8px;
    padding: 3px 10px; font-size: @fs_xs;
}
QPushButton[variant="tiny"]:hover { background-color: @surface_2; color: @text; }
QPushButton[variant="pill"] {
    background-color: @surface; border: 1px solid @border; border-radius: 12px; padding: 7px 14px;
}
QPushButton[variant="pill"]:hover { border: 1px solid @accent; }

/* ── Inputs ─────────────────────────────────────────── */
QLineEdit, QPlainTextEdit, QTextEdit {
    background-color: @surface_2; border: 1px solid @border; border-radius: 10px;
    padding: 8px 12px; selection-background-color: @accent; selection-color: @accent_text;
}
QLineEdit:focus, QPlainTextEdit:focus { border: 1px solid @accent; }
QLineEdit:read-only { color: @text_2; }
QSpinBox, QDoubleSpinBox {
    background-color: @surface_2; border: 1px solid @border; border-radius: 10px;
    padding: 6px 10px; min-height: 22px;
}
QSpinBox:focus, QDoubleSpinBox:focus { border: 1px solid @accent; }
QSpinBox::up-button, QDoubleSpinBox::up-button {
    subcontrol-origin: border; subcontrol-position: top right; width: 22px; border: none;
    background: transparent; margin-top: 2px; margin-right: 2px;
}
QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border; subcontrol-position: bottom right; width: 22px; border: none;
    background: transparent; margin-bottom: 2px; margin-right: 2px;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: @img_chevron_up; width: 10px; height: 10px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: @img_chevron_down; width: 10px; height: 10px; }
QComboBox {
    background-color: @surface_2; border: 1px solid @border; border-radius: 10px;
    padding: 7px 12px; min-height: 22px;
}
QComboBox:hover, QComboBox:focus { border: 1px solid @accent; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox::down-arrow { image: @img_chevron_down; width: 12px; height: 12px; }
QComboBox QAbstractItemView {
    background-color: @surface; border: 1px solid @border_strong; border-radius: 10px;
    padding: 4px; outline: none; selection-background-color: @accent_soft; selection-color: @text;
}
QCheckBox { spacing: 10px; background: transparent; }
QCheckBox::indicator {
    width: 18px; height: 18px; border: 1px solid @border_strong; border-radius: 6px;
    background-color: @surface_2;
}
QCheckBox::indicator:hover { border: 1px solid @accent; }
QCheckBox::indicator:checked { background-color: @accent; border: 1px solid @accent; image: @img_check; }
QSlider::groove:horizontal { border: none; height: 4px; background-color: @surface_3; border-radius: 2px; }
QSlider::sub-page:horizontal { background-color: @accent; border-radius: 2px; }
QSlider::handle:horizontal {
    background-color: @accent; width: 16px; height: 16px; margin: -6px 0; border-radius: 8px;
}
QSlider::handle:horizontal:hover { background-color: @accent_hover; }
QProgressBar {
    background-color: @surface_3; border: none; border-radius: 3px; max-height: 6px; min-height: 6px;
    text-align: center; color: transparent;
}
QProgressBar::chunk { background-color: @accent; border-radius: 3px; }
QGroupBox {
    background-color: @surface; border: 1px solid @border; border-radius: 14px;
    margin-top: 22px; padding: 18px 14px 12px 14px; font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin; subcontrol-position: top left; left: 14px; padding: 0 6px;
    color: @text_2; background-color: @bg;
}

/* ── Scrollbars ─────────────────────────────────────── */
QScrollBar:vertical { width: 10px; background: transparent; margin: 2px; }
QScrollBar::handle:vertical { background-color: @scrollbar; border-radius: 3px; min-height: 36px; }
QScrollBar::handle:vertical:hover { background-color: @border_strong; }
QScrollBar:horizontal { height: 10px; background: transparent; margin: 2px; }
QScrollBar::handle:horizontal { background-color: @scrollbar; border-radius: 3px; min-width: 36px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; background: none; border: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

/* ── Menus ──────────────────────────────────────────── */
QMenuBar { background-color: @bg; color: @text; border-bottom: 1px solid @border; padding: 2px 6px; }
QMenuBar::item { background: transparent; padding: 5px 10px; border-radius: 6px; }
QMenuBar::item:selected { background-color: @surface_2; }
QMenu {
    background-color: @surface; border: 1px solid @border_strong; border-radius: 10px; padding: 6px;
}
QMenu::item { padding: 8px 22px 8px 14px; border-radius: 7px; }
QMenu::item:selected { background-color: @accent_soft; }
QMenu::separator { height: 1px; background: @border; margin: 5px 8px; }

/* ── Settings dialog ────────────────────────────────── */
QListWidget#settingsNav {
    background-color: @surface; border: none; border-@sidebar_edge: 1px solid @border;
    padding: 10px 8px; outline: none;
}
QListWidget#settingsNav::item { padding: 11px 14px; border-radius: 10px; margin: 2px 0; color: @text_2; }
QListWidget#settingsNav::item:hover { background-color: @surface_2; }
QListWidget#settingsNav::item:selected { background-color: @accent_soft; color: @accent; }
QFrame#dialogFooter { background-color: @surface; border: none; border-top: 1px solid @border; }
QScrollArea#pageScroll { background: transparent; border: none; }

QFrame#themeCard { background: transparent; border: 2px solid @border; border-radius: 14px; }
QFrame#themeCard[selected="true"] { background-color: @accent_soft; border: 2px solid @accent; }

/* ── Model manager ──────────────────────────────────── */
QFrame#modelCard { background-color: @surface; border: 1px solid @border; border-radius: 16px; }
QFrame#modelCard[active="true"] { border: 1px solid @accent; }
QLabel#modelName { font-size: @fs_lg; font-weight: 600; }
QLabel#tag {
    background-color: @surface_2; color: @text_2; border-radius: 8px; padding: 2px 9px;
    font-size: @fs_xs; font-weight: 600;
}
QLabel#tag[kind="npu"] { background-color: rgba(56, 214, 196, 0.16); color: @npu; }
QLabel#tag[kind="ok"] { background-color: rgba(63, 209, 154, 0.16); color: @success; }
QLabel#stat { color: @text_3; font-size: @fs_xs; }

/* ── Update banner ──────────────────────────────────── */
QFrame#updateBanner { background-color: @accent_soft; border: none; border-bottom: 1px solid @border; }

/* ── Message boxes ──────────────────────────────────── */
QMessageBox, QInputDialog { background-color: @bg; }
QSplitter::handle { background: transparent; }
"""


def build_stylesheet(resolved: str, language: str = "fa", font_size: int = 14,
                     rtl: bool = True) -> str:
    """Generate the application stylesheet for a resolved theme."""
    c = get_colors(resolved)
    assets = _write_theme_assets(c)

    tokens: Dict[str, str] = {k: str(v) for k, v in c.items() if isinstance(v, str)}
    tokens.update({
        "font": font_stack(language),
        "mono": MONO_STACK,
        "fs": f"{font_size}px",
        "fs_xs": f"{max(9, font_size - 3)}px",
        "fs_sm": f"{max(10, font_size - 1)}px",
        "fs_lg": f"{font_size + 3}px",
        "fs_xl": f"{font_size + 8}px",
        # Edge of the sidebar that touches the chat area (flips for RTL)
        "sidebar_edge": "left" if rtl else "right",
        "img_check": assets["check"],
        "img_chevron_down": assets["chevron_down"],
        "img_chevron_up": assets["chevron_up"],
    })

    # Longest tokens first so "@accent_hover" is not clobbered by "@accent"
    def repl(match: "re.Match") -> str:
        return tokens.get(match.group(1), match.group(0))

    return re.sub(r"@([a-z_0-9]+)", repl, _QSS)


def build_palette(resolved: str) -> QPalette:
    """Matching QPalette so widgets that ignore QSS (native dialogs, etc.)
    still get correct colours."""
    c = get_colors(resolved)
    p = QPalette()
    R = QPalette.ColorRole
    p.setColor(R.Window, QColor(c["bg"]))
    p.setColor(R.WindowText, QColor(c["text"]))
    p.setColor(R.Base, QColor(c["surface_2"]))
    p.setColor(R.AlternateBase, QColor(c["surface"]))
    p.setColor(R.ToolTipBase, QColor(c["surface_2"]))
    p.setColor(R.ToolTipText, QColor(c["text"]))
    p.setColor(R.Text, QColor(c["text"]))
    p.setColor(R.PlaceholderText, QColor(c["text_3"]))
    p.setColor(R.Button, QColor(c["surface_2"]))
    p.setColor(R.ButtonText, QColor(c["text"]))
    p.setColor(R.BrightText, QColor(c["danger"]))
    p.setColor(R.Highlight, QColor(c["accent"]))
    p.setColor(R.HighlightedText, QColor(c["accent_text"]))
    p.setColor(R.Link, QColor(c["link"]))
    p.setColor(R.Mid, QColor(c["border"]))
    p.setColor(R.Dark, QColor(c["border_strong"]))
    p.setColor(R.Light, QColor(c["surface_3"]))
    p.setColor(R.Shadow, QColor(0, 0, 0))
    disabled = QPalette.ColorGroup.Disabled
    p.setColor(disabled, R.Text, QColor(c["text_3"]))
    p.setColor(disabled, R.ButtonText, QColor(c["text_3"]))
    p.setColor(disabled, R.WindowText, QColor(c["text_3"]))
    return p


# ─────────────────────────────────────────────────────────────────
#  Windows title bar (dark caption) - no-op on other platforms
# ─────────────────────────────────────────────────────────────────

def apply_titlebar(widget: QWidget, resolved: str):
    """Match the native Windows title bar to the theme (Win10 20H1+/Win11)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        hwnd = int(widget.winId())
        c = get_colors(resolved)
        dwm = ctypes.windll.dwmapi

        dark = ctypes.c_int(1 if c["is_dark"] else 0)
        # 20 = DWMWA_USE_IMMERSIVE_DARK_MODE (19 on early Win10 builds)
        for attr in (20, 19):
            if dwm.DwmSetWindowAttribute(
                    wintypes.HWND(hwnd), attr, ctypes.byref(dark), ctypes.sizeof(dark)) == 0:
                break

        # Windows 11: caption + text colour (ignored on Win10)
        def colorref(hex_color: str) -> int:
            col = QColor(hex_color)
            return col.red() | (col.green() << 8) | (col.blue() << 16)

        caption = ctypes.c_int(colorref(str(c["bg"])))
        text = ctypes.c_int(colorref(str(c["text"])))
        dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), 35, ctypes.byref(caption), 4)
        dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), 36, ctypes.byref(text), 4)
    except Exception as e:  # pragma: no cover - platform specific
        logger.debug(f"Title bar theming skipped: {e}")


# ─────────────────────────────────────────────────────────────────
#  Theme manager
# ─────────────────────────────────────────────────────────────────

class ThemeManager(QObject):
    """Applies a theme to the whole application and notifies widgets that
    paint their own colours (icons, rendered HTML)."""

    theme_changed = Signal(str)   # resolved theme name

    _instance: Optional["ThemeManager"] = None

    def __new__(cls):
        if cls._instance is None:
            inst = super().__new__(cls)
            cls._instance = inst
        return cls._instance

    def __init__(self):
        if getattr(self, "_initialized", False):
            return
        super().__init__()
        self._initialized = True
        self._mode = "system"
        self._language = "fa"
        self._font_size = 14
        self._resolved = "dark"
        self._connected_scheme = False

    # ── queries ──────────────────────────────────────────────────

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def resolved(self) -> str:
        return self._resolved

    @property
    def colors(self) -> Dict[str, object]:
        return get_colors(self._resolved)

    @staticmethod
    def system_prefers_dark() -> bool:
        hints = QGuiApplication.styleHints()
        scheme = getattr(hints, "colorScheme", None)
        if scheme is not None:
            try:
                return scheme() == Qt.ColorScheme.Dark
            except Exception:
                pass
        # Qt < 6.5 fallback: look at the platform palette's lightness
        return QGuiApplication.palette().color(QPalette.ColorRole.Window).lightness() < 128

    def resolve(self, mode: str) -> str:
        if mode in ("light", "dark", "oled"):
            return mode
        return "dark" if self.system_prefers_dark() else "light"

    # ── applying ─────────────────────────────────────────────────

    def apply(self, mode: str, language: str = "fa", font_size: int = 14):
        app = QApplication.instance()
        if app is None:
            return
        self._mode = mode
        self._language = language
        self._font_size = font_size
        self._resolved = self.resolve(mode)

        load_fonts()
        if QApplication.style().objectName().lower() != "fusion":
            fusion = QStyleFactory.create("Fusion")
            if fusion is not None:
                app.setStyle(fusion)

        rtl = language == "fa"
        app.setLayoutDirection(
            Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight
        )
        base_font = QFont()
        base_font.setFamilies(
            [f.strip().strip("'") for f in font_stack(language).split(",")
             if f.strip().strip("'") != "sans-serif"]
        )
        base_font.setPixelSize(font_size)
        app.setFont(base_font)
        app.setPalette(build_palette(self._resolved))
        app.setStyleSheet(build_stylesheet(self._resolved, language, font_size, rtl))

        if not self._connected_scheme:
            hints = QGuiApplication.styleHints()
            signal = getattr(hints, "colorSchemeChanged", None)
            if signal is not None:
                signal.connect(self._on_system_scheme_changed)
            self._connected_scheme = True

        for widget in app.topLevelWidgets():
            if widget.isVisible():
                apply_titlebar(widget, self._resolved)
        self.theme_changed.emit(self._resolved)

    def _on_system_scheme_changed(self, *_):
        if self._mode == "system":
            self.apply("system", self._language, self._font_size)


def theme() -> ThemeManager:
    """Convenience accessor."""
    return ThemeManager()


# Backwards-compatible helper (older code imported get_stylesheet)
def get_stylesheet(theme_name: str = "dark") -> str:
    return build_stylesheet(theme_name if theme_name in Colors.BY_NAME else "dark")

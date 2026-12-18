"""
EdgeMind NPU - Message rendering
Markdown (via the `markdown` package), fenced code blocks with syntax
colouring and a copy button, and the user / assistant message widgets.

Text direction is detected per paragraph, so a Persian answer containing an
English code snippet (or the reverse) is laid out correctly.
"""

import html
import math
import re
import webbrowser
from datetime import datetime
from typing import List, Optional, Tuple
from urllib.parse import urlparse

from PySide6.QtCore import QRegularExpression, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QGuiApplication, QSyntaxHighlighter,
    QTextCharFormat, QTextOption,
)
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSizePolicy,
    QTextBrowser, QVBoxLayout, QWidget,
)

from src.ui.i18n import tr
from src.ui.icons import icon
from src.ui.styles import MONO_STACK, ThemeManager

try:
    import markdown as _markdown
except ImportError:          # degrade gracefully: show plain text
    _markdown = None


# ─────────────────────────────────────────────────────────────────
#  Markdown → safe HTML
# ─────────────────────────────────────────────────────────────────

_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})\s*([\w+#.\-]*)\s*$")
_ALLOWED_TAGS = {
    "p", "br", "strong", "b", "em", "i", "code", "pre", "ul", "ol", "li",
    "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "table", "thead",
    "tbody", "tr", "th", "td", "a", "hr", "del", "s", "span",
}
_TAG_RE = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)([^>]*)>")
_SAFE_HREF = re.compile(r'href\s*=\s*"((?:https?:|mailto:)[^"]*)"', re.I)


def split_segments(text: str) -> List[Tuple]:
    """Split text into ('text', str) and ('code', lang, body, closed) parts.
    An unterminated fence (a reply that is still streaming) is a code part
    with closed=False."""
    segments: List[Tuple] = []
    buf: List[str] = []
    code: List[str] = []
    fence: Optional[Tuple[str, int]] = None
    lang = ""

    for line in text.split("\n"):
        m = _FENCE.match(line)
        if fence is None:
            if m:
                if buf:
                    segments.append(("text", "\n".join(buf)))
                    buf = []
                fence = (m.group(1)[0], len(m.group(1)))
                lang = m.group(2)
                code = []
            else:
                buf.append(line)
        else:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= fence[1] \
                    and not m.group(2):
                segments.append(("code", lang, "\n".join(code), True))
                fence = None
            else:
                code.append(line)
    if fence is not None:
        segments.append(("code", lang, "\n".join(code), False))
    elif buf:
        segments.append(("text", "\n".join(buf)))
    return segments


def _sanitize(html_text: str) -> str:
    """Keep only a small whitelist of tags; everything else is shown as text."""
    def repl(m: "re.Match") -> str:
        closing, name, attrs = m.group(1), m.group(2).lower(), m.group(3)
        if name not in _ALLOWED_TAGS:
            return html.escape(m.group(0))
        if closing:
            return f"</{name}>"
        if name == "a":
            href = _SAFE_HREF.search(attrs)
            return f'<a href="{href.group(1)}">' if href else "<a>"
        return f"<{name}>" if not attrs.strip().endswith("/") else f"<{name}/>"
    return _TAG_RE.sub(repl, html_text)


def markdown_to_html(text: str) -> str:
    if _markdown is None:
        return "<p>" + html.escape(text).replace("\n", "<br>") + "</p>"
    body = _markdown.markdown(text, extensions=["tables", "sane_lists"])
    body = _sanitize(body)
    return body.replace("<table>", '<table border="1" cellspacing="0" cellpadding="7">')


def _stylesheet(c) -> str:
    return (
        f"p {{ margin: 0 0 9px 0; }}"
        f"h1 {{ font-size: 21px; margin: 12px 0 6px 0; }}"
        f"h2 {{ font-size: 18px; margin: 11px 0 5px 0; }}"
        f"h3 {{ font-size: 16px; margin: 10px 0 4px 0; }}"
        f"h4, h5, h6 {{ font-size: 14px; margin: 8px 0 4px 0; }}"
        f"ul, ol {{ margin: 2px 0 9px 0; }}"
        f"li {{ margin: 2px 0; }}"
        f"a {{ color: {c['link']}; text-decoration: none; }}"
        f"code {{ font-family: {MONO_STACK}; background-color: {c['inline_code']}; }}"
        f"pre {{ font-family: {MONO_STACK}; background-color: {c['code_bg']}; margin: 4px 0 9px 0; }}"
        f"blockquote {{ margin: 4px 12px 9px 12px; color: {c['text_2']}; }}"
        f"table {{ margin: 4px 0 9px 0; border-color: {c['border_strong']}; }}"
        f"th {{ background-color: {c['surface_2']}; font-weight: 600; }}"
        f"hr {{ background-color: {c['border']}; }}"
    )


# ─────────────────────────────────────────────────────────────────
#  Auto-height rich text view
# ─────────────────────────────────────────────────────────────────

class AutoHeightBrowser(QTextBrowser):
    """Read-only text view that is exactly as tall as its content and
    chooses the direction (LTR / RTL) of each paragraph by itself."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("md")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setOpenLinks(False)
        self.anchorClicked.connect(self._open_link)
        self.document().setDocumentMargin(0)
        opt = self.document().defaultTextOption()
        opt.setTextDirection(Qt.LayoutDirection.LayoutDirectionAuto)
        opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.document().setDefaultTextOption(opt)
        self.document().documentLayout().documentSizeChanged.connect(self._fit)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self._last = None

    def _fit(self, size):
        height = int(math.ceil(size.height())) + 2
        if height != self.height():
            self.setFixedHeight(max(height, 4))
        # QTextDocument's reported size leaves out the outer paragraph
        # margins, which clipped the last line(s). The scroll range tells the
        # real overflow, so grow by exactly that once layout has settled.
        QTimer.singleShot(0, self._absorb_overflow)

    def _absorb_overflow(self):
        extra = self.verticalScrollBar().maximum()
        if extra > 0:
            self.setFixedHeight(self.height() + extra)

    @staticmethod
    def _open_link(url: QUrl):
        if urlparse(url.toString()).scheme in ("http", "https", "mailto"):
            webbrowser.open(url.toString())

    def set_markdown_text(self, text: str, force: bool = False):
        if text == self._last and not force:
            return
        self._last = text
        c = ThemeManager().colors
        self.document().setDefaultStyleSheet(_stylesheet(c))
        self.setHtml(markdown_to_html(text))

    def set_plain(self, text: str):
        self._last = text
        self.setPlainText(text)

    def ideal_width(self, max_width: int) -> int:
        # Measure with the font the widget really uses (the stylesheet font
        # only applies once the widget is polished); otherwise the bubble is
        # a few pixels too narrow and short messages wrap.
        self.ensurePolished()
        doc = self.document().clone()
        doc.setDefaultFont(self.font())
        doc.setTextWidth(max_width)
        return min(max_width, int(math.ceil(doc.idealWidth())) + 10)


# ─────────────────────────────────────────────────────────────────
#  Syntax colouring
# ─────────────────────────────────────────────────────────────────

_KEYWORDS = {
    "python": "and as assert async await break class continue def del elif else except finally for from global if "
              "import in is lambda nonlocal not or pass raise return try while with yield None True False self",
    "js": "async await break case catch class const continue debugger default delete do else export extends "
          "finally for function if import in instanceof let new of return static super switch this throw try "
          "typeof var void while with yield null undefined true false",
    "c": "auto break case char class const continue default do double else enum extern float for goto if inline "
         "int long namespace new private protected public register return short signed sizeof static struct "
         "switch template this throw try typedef union unsigned using virtual void volatile while bool true "
         "false null nullptr fn let mut impl trait pub use mod match func package interface go defer chan "
         "string var type range select",
    "shell": "if then else elif fi for while do done case esac function in return exit echo export cd ls "
             "cat grep sed awk git pip python npm sudo",
    "json": "true false null",
}
_LANG_FAMILY = {
    "py": "python", "python": "python", "python3": "python",
    "js": "js", "javascript": "js", "ts": "js", "typescript": "js", "jsx": "js", "tsx": "js", "node": "js",
    "c": "c", "cpp": "c", "c++": "c", "cs": "c", "csharp": "c", "java": "c", "go": "c", "rust": "c",
    "rs": "c", "kotlin": "c", "swift": "c", "php": "c", "dart": "c",
    "sh": "shell", "bash": "shell", "shell": "shell", "zsh": "shell", "powershell": "shell", "ps1": "shell",
    "json": "json",
}


class CodeHighlighter(QSyntaxHighlighter):
    """Small regex based highlighter (strings, comments, numbers, keywords)."""

    def __init__(self, document, lang: str, colors):
        super().__init__(document)
        family = _LANG_FAMILY.get((lang or "").lower(), "c" if lang else "")
        self._rules = []

        def fmt(color: str, bold=False, italic=False) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Weight.DemiBold)
            f.setFontItalic(italic)
            return f

        dark = colors["is_dark"]
        kw = "#c792ea" if dark else "#7c3aed"
        string = "#9ece6a" if dark else "#15803d"
        number = "#ff9e64" if dark else "#c2410c"
        comment = "#6b7489" if dark else "#7a8396"
        func = "#7aa2f7" if dark else "#1d4ed8"

        words = _KEYWORDS.get(family, "")
        if words:
            pattern = r"\b(?:" + "|".join(words.split()) + r")\b"
            self._rules.append((QRegularExpression(pattern), fmt(kw, bold=True)))
        self._rules.append((QRegularExpression(r"\b[A-Za-z_][A-Za-z0-9_]*(?=\()"), fmt(func)))
        self._rules.append((QRegularExpression(r"\b\d+(?:\.\d+)?\b"), fmt(number)))
        self._rules.append((QRegularExpression(r"\"(?:[^\"\\\\]|\\\\.)*\"|'(?:[^'\\\\]|\\\\.)*'|`[^`]*`"),
                            fmt(string)))
        if family in ("python", "shell"):
            self._rules.append((QRegularExpression(r"#[^\n]*"), fmt(comment, italic=True)))
        if family in ("js", "c", ""):
            self._rules.append((QRegularExpression(r"//[^\n]*|/\*.*?\*/"), fmt(comment, italic=True)))

    def highlightBlock(self, text: str):
        for regex, fmt in self._rules:
            it = regex.globalMatch(text)
            while it.hasNext():
                m = it.next()
                self.setFormat(m.capturedStart(), m.capturedLength(), fmt)


# ─────────────────────────────────────────────────────────────────
#  Code block
# ─────────────────────────────────────────────────────────────────

class CodeBlock(QFrame):
    MAX_HEIGHT = 440

    def __init__(self, lang: str = "", code: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("codeBlock")
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)   # code is always LTR
        self._lang = lang
        self._code = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("codeHeader")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(14, 6, 8, 6)
        self._lang_label = QLabel(lang.upper() or "CODE")
        self._lang_label.setObjectName("codeLang")
        hl.addWidget(self._lang_label)
        hl.addStretch()
        self._copy_btn = QPushButton(tr("chat.copy"))
        self._copy_btn.setProperty("variant", "tiny")
        self._copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_btn.clicked.connect(self._copy)
        hl.addWidget(self._copy_btn)
        layout.addWidget(header)

        self._view = QPlainTextEdit()
        self._view.setObjectName("codeView")
        self._view.setReadOnly(True)
        self._view.setFrameShape(QFrame.Shape.NoFrame)
        self._view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        mono = QFont()
        mono.setFamilies([f.strip("' ") for f in MONO_STACK.split(",") if "monospace" not in f])
        mono.setStyleHint(QFont.StyleHint.Monospace)
        self._view.setFont(mono)
        layout.addWidget(self._view)

        self._highlighter = CodeHighlighter(self._view.document(), lang, ThemeManager().colors)
        self.set_code(code)

    def set_code(self, code: str):
        if code == self._code:
            return
        self._code = code
        self._view.setPlainText(code)
        self._fit()

    def _fit(self):
        fm = QFontMetrics(self._view.font())
        lines = max(1, self._code.count("\n") + 1)
        height = lines * fm.lineSpacing() + 22
        self._view.setFixedHeight(min(height, self.MAX_HEIGHT))

    def restyle(self):
        self._highlighter.setDocument(None)
        self._highlighter = CodeHighlighter(self._view.document(), self._lang, ThemeManager().colors)

    def _copy(self):
        QGuiApplication.clipboard().setText(self._code)
        self._copy_btn.setText(tr("chat.copied"))
        QTimer.singleShot(1500, lambda: self._copy_btn.setText(tr("chat.copy")))


# ─────────────────────────────────────────────────────────────────
#  Markdown view = alternating text / code segments
# ─────────────────────────────────────────────────────────────────

class MarkdownView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(8)
        self._widgets: List[QWidget] = []
        self._text = ""
        ThemeManager().theme_changed.connect(self._on_theme)

    def text(self) -> str:
        return self._text

    def set_markdown(self, text: str, force: bool = False):
        if text == self._text and not force:
            return
        self._text = text
        segments = [s for s in split_segments(text)
                    if not (s[0] == "text" and not s[1].strip())]
        for i, seg in enumerate(segments):
            existing = self._widgets[i] if i < len(self._widgets) else None
            if seg[0] == "text":
                if not isinstance(existing, AutoHeightBrowser):
                    existing = self._replace(i, AutoHeightBrowser())
                existing.set_markdown_text(seg[1], force)
            else:
                _, lang, body, _closed = seg
                if not isinstance(existing, CodeBlock) or existing._lang != lang:
                    existing = self._replace(i, CodeBlock(lang))
                existing.set_code(body)
        while len(self._widgets) > len(segments):
            w = self._widgets.pop()
            self._layout.removeWidget(w)
            w.hide()
            w.setParent(None)
            w.deleteLater()

    def _replace(self, index: int, widget: QWidget) -> QWidget:
        if index < len(self._widgets):
            old = self._widgets[index]
            self._layout.removeWidget(old)
            old.hide()
            old.setParent(None)
            old.deleteLater()
            self._widgets[index] = widget
        else:
            self._widgets.append(widget)
        self._layout.insertWidget(index, widget)
        return widget

    def _on_theme(self, _):
        for w in self._widgets:
            if isinstance(w, AutoHeightBrowser):
                w.set_markdown_text(w._last or "", force=True)
            elif isinstance(w, CodeBlock):
                w.restyle()


# ─────────────────────────────────────────────────────────────────
#  Messages
# ─────────────────────────────────────────────────────────────────

def _fmt_time(ts) -> str:
    if isinstance(ts, datetime):
        return ts.strftime("%H:%M")
    return ""


class MessageWidget(QWidget):
    """One chat message. role: 'user' | 'assistant'."""

    copy_requested = Signal(str)

    def __init__(self, role: str, content: str = "", timestamp=None,
                 attachments: Optional[list] = None, show_time: bool = True,
                 model_name: str = "", parent=None):
        super().__init__(parent)
        self.role = role
        self._content = content
        self._model_name = model_name
        self._finished = role == "user"
        self._typing_timer: Optional[QTimer] = None
        self._dots = 0
        # Rows are always laid out left-to-right so the user's bubble stays
        # on the right and the assistant on the left, in both languages;
        # the *text* inside chooses its own direction.
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        if role == "user":
            self._build_user(content, timestamp, attachments or [], show_time)
        else:
            self._build_assistant(content, timestamp, show_time)

    # ── user ─────────────────────────────────────────────────────

    def _build_user(self, content, timestamp, attachments, show_time):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 6, 0, 6)
        root.addStretch(1)

        col = QVBoxLayout()
        col.setSpacing(4)
        self._bubble = QFrame()
        self._bubble.setObjectName("userBubble")
        bl = QVBoxLayout(self._bubble)
        bl.setContentsMargins(16, 11, 16, 11)
        bl.setSpacing(8)

        self._user_text = AutoHeightBrowser()
        self._user_text.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._user_text.set_plain(content)
        if content.strip():
            bl.addWidget(self._user_text)
        else:
            self._user_text.hide()

        for att in attachments:
            name = att.get("name", "") if isinstance(att, dict) else str(att).replace("\\", "/").split("/")[-1]
            chip = QLabel(" " + name)
            chip.setObjectName("tag")
            chip.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            bl.addWidget(chip, 0, Qt.AlignmentFlag.AlignLeft)
        col.addWidget(self._bubble, 0, Qt.AlignmentFlag.AlignRight)

        if show_time and timestamp:
            ts = QLabel(_fmt_time(timestamp))
            ts.setObjectName("timestamp")
            col.addWidget(ts, 0, Qt.AlignmentFlag.AlignRight)
        root.addLayout(col, 0)
        self._max_width = 640
        self._apply_user_width()

    def _apply_user_width(self):
        if self.role != "user" or not self._user_text.isVisible() and not self._content.strip():
            return
        text_max = max(120, self._max_width - 34)
        width = self._user_text.ideal_width(text_max)
        self._user_text.setFixedWidth(max(24, width))

    def set_available_width(self, width: int):
        """Called by the chat area when its column width changes."""
        if self.role == "user":
            new_max = int(width * 0.8)
            if new_max != self._max_width:
                self._max_width = new_max
                self._apply_user_width()

    # ── assistant ────────────────────────────────────────────────

    def _build_assistant(self, content, timestamp, show_time):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 8, 0, 8)
        root.setSpacing(14)

        avatar = QLabel("E")
        avatar.setObjectName("avatar")
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setFixedSize(30, 30)
        root.addWidget(avatar, 0, Qt.AlignmentFlag.AlignTop)

        col = QVBoxLayout()
        col.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(8)
        name = QLabel(self._model_name or "EdgeMind")
        name.setObjectName("roleName")
        head.addWidget(name)
        self._time_label = QLabel(_fmt_time(timestamp) if show_time and timestamp else "")
        self._time_label.setObjectName("timestamp")
        head.addWidget(self._time_label)
        head.addStretch()
        col.addLayout(head)

        self._typing = QLabel("●")
        self._typing.setObjectName("typing")
        col.addWidget(self._typing)

        self._md = MarkdownView()
        col.addWidget(self._md)

        self._error_label = QLabel()
        self._error_label.setWordWrap(True)
        self._error_label.hide()
        col.addWidget(self._error_label)

        self._footer = QWidget()
        fl = QHBoxLayout(self._footer)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(6)
        self._copy_btn = QPushButton()
        self._copy_btn.setProperty("variant", "icon")
        self._copy_btn.setFixedSize(30, 28)
        self._copy_btn.setToolTip(tr("chat.copy"))
        self._copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_btn.clicked.connect(self._copy)
        fl.addWidget(self._copy_btn)
        self._stats = QLabel("")
        self._stats.setObjectName("timestamp")
        fl.addWidget(self._stats)
        fl.addStretch()
        col.addWidget(self._footer)
        root.addLayout(col, 1)
        self._refresh_copy_icon()
        ThemeManager().theme_changed.connect(lambda _: self._refresh_copy_icon())

        if content:
            self._typing.hide()
            self._md.set_markdown(content)
            self._footer.setVisible(True)
        else:
            self._footer.hide()
            self._start_typing()

    def _refresh_copy_icon(self):
        self._copy_btn.setIcon(icon("copy", str(ThemeManager().colors["text_3"]), 16))

    def _start_typing(self):
        self._typing_timer = QTimer(self)
        self._typing_timer.timeout.connect(self._tick_typing)
        self._typing_timer.start(380)
        self._tick_typing()

    def _tick_typing(self):
        self._dots = (self._dots + 1) % 4
        self._typing.setText("●" * max(1, self._dots) + "  " + tr("chat.thinking"))

    def _stop_typing(self):
        if self._typing_timer is not None:
            self._typing_timer.stop()
            self._typing_timer = None
        self._typing.hide()

    def set_text(self, text: str):
        """Replace the assistant text (used while streaming)."""
        if self.role != "assistant":
            return
        if text and self._typing.isVisible():
            self._stop_typing()
        self._content = text
        self._md.set_markdown(text)

    def finish(self, stats: str = ""):
        self._stop_typing()
        self._finished = True
        self._stats.setText(stats)
        self._footer.setVisible(bool(self._content.strip()))

    def show_error(self, message: str):
        self._stop_typing()
        c = ThemeManager().colors
        self._error_label.setStyleSheet(f"color: {c['danger']};")
        self._error_label.setText("⚠  " + message)
        self._error_label.show()
        self._footer.setVisible(bool(self._content.strip()))

    def _copy(self):
        QGuiApplication.clipboard().setText(self._content)
        self.copy_requested.emit(self._content)
        self._copy_btn.setIcon(icon("check", str(ThemeManager().colors["success"]), 16))
        QTimer.singleShot(1400, self._refresh_copy_icon)

    @property
    def content(self) -> str:
        return self._content

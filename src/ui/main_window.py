"""
EdgeMind NPU - Main Window
Brings the sidebar, chat, composer and dialogs together.

Everything that can take time (hardware detection, model loading, reply
generation, update check) runs on worker threads, so the window never
freezes. A reply is always finished through a single code path, whether it
completed, was stopped, or failed.
"""

import json
import logging
import re
import time
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QObject, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout,
    QWidget, QMainWindow,
)

from src.ai_engine.base import EngineError
from src.ai_engine.engine_manager import EngineManager
from src.config import (
    APP_AUTHOR, APP_NAME, APP_VERSION, AVAILABLE_MODELS, BASE_DIR,
    DEFAULT_SYSTEM_PROMPT, UI_CONFIG,
)
from src.database.db_manager import DatabaseManager
from src.model_manager.manager import ModelManager
from src.ui import i18n
from src.ui.dialogs import confirm, info
from src.ui.i18n import tr
from src.ui.icons import icon
from src.ui.styles import ThemeManager, apply_titlebar
from src.ui.widgets.chat_area import ChatArea
from src.ui.widgets.message_input import MessageInput
from src.ui.widgets.resource_monitor import ResourceMonitor
from src.ui.widgets.sidebar import ElidedLabel, Sidebar
from src.ui.widgets.toast import Toast
from src.ui.windows.model_manager_window import ModelManagerWindow
from src.ui.windows.settings_window import SettingsWindow
from src.utils.file_processor import FileProcessor
from src.utils.settings import SettingsManager
from src.utils.updater import UpdateInfo, check_for_update

logger = logging.getLogger(__name__)

THEME_ORDER = ["system", "light", "dark", "oled"]
STREAM_FLUSH_MS = 40


def _local(dt: Optional[datetime]) -> Optional[datetime]:
    """Timestamps are stored as naive UTC; show them in local time."""
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc).astimezone()


def _safe_filename(text: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", text).strip(" .")
    return cleaned[:60] or "chat"


# ─────────────────────────────────────────────────────────────────
#  Worker threads
# ─────────────────────────────────────────────────────────────────

class HardwareWorker(QThread):
    detected = Signal(object)

    def run(self):
        try:
            self.detected.emit(EngineManager().hardware.detect())
        except Exception as e:
            logger.error(f"Hardware detection failed: {e}")
            self.detected.emit(None)


class ModelLoadWorker(QThread):
    finished_load = Signal(bool, str, str)      # ok, model_id, error

    def __init__(self, model_id: str, parent=None):
        super().__init__(parent)
        self._model_id = model_id

    def run(self):
        try:
            mm = ModelManager()
            ok = mm.load_model(self._model_id)
            self.finished_load.emit(ok, self._model_id, "" if ok else (mm.last_error or ""))
        except Exception as e:
            logger.error(f"Model load crashed: {e}", exc_info=True)
            self.finished_load.emit(False, self._model_id, str(e))


class GenerationThread(QThread):
    token = Signal(str)
    # text, seconds, chunk count, status ("ok" | "stopped" | "error"), error text
    finished_gen = Signal(str, float, int, str, str)

    def __init__(self, engine: EngineManager, messages: list, parent=None):
        super().__init__(parent)
        self._engine = engine
        self._messages = messages
        self._stop = False

    def stop(self):
        self._stop = True
        self._engine.stop_generation()

    def run(self):
        start = time.time()
        parts: List[str] = []
        status, error = "ok", ""
        stream = None
        try:
            stream = self._engine.generate_stream(self._messages)
            for piece in stream:
                if self._stop:
                    break
                parts.append(piece)
                self.token.emit(piece)
        except EngineError as e:
            status, error = "error", str(e)
        except Exception as e:
            logger.error(f"Generation crashed: {e}", exc_info=True)
            status, error = "error", str(e)
        finally:
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass
        if status == "ok" and self._stop:
            status = "stopped"
        self.finished_gen.emit("".join(parts), time.time() - start, len(parts), status, error)


class UpdateWorker(QThread):
    done = Signal(object)

    def run(self):
        self.done.emit(check_for_update())


# ─────────────────────────────────────────────────────────────────
#  Main window
# ─────────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    reload_requested = Signal()      # language changed: rebuild the window

    def __init__(self):
        super().__init__()
        self._db = DatabaseManager()
        self._engine = EngineManager()
        self._models = ModelManager()
        self._settings = SettingsManager()
        self._theme = ThemeManager()
        self._files = FileProcessor()

        self._conv_id: Optional[str] = None
        self._conv_has_messages = False
        self._generating = False
        self._loading_model = False
        self._gen_thread: Optional[GenerationThread] = None
        self._load_thread: Optional[ModelLoadWorker] = None
        self._assistant_widget = None
        self._stream_text = ""
        self._stream_dirty = False
        self._update_url = ""
        self.keep_model_on_close = False     # set during a UI reload

        self._flush_timer = QTimer(self)
        self._flush_timer.setInterval(STREAM_FLUSH_MS)
        self._flush_timer.timeout.connect(self._flush_stream)

        self._setup_window()
        self._setup_ui()
        self._setup_shortcuts()
        self._setup_connections()
        self._refresh_sidebar()
        self._update_model_ui()
        self._show_current()

        # Keep startup instant: slow work happens off the UI thread.
        self._hw_thread = HardwareWorker(self)
        self._hw_thread.detected.connect(self._on_hardware_detected)
        self._hw_thread.start()
        QTimer.singleShot(250, self._auto_load_model)
        if self._settings.settings.ui.check_updates:
            QTimer.singleShot(4000, lambda: self._check_updates(manual=False))

    # ── setup ────────────────────────────────────────────────────

    def _setup_window(self):
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(UI_CONFIG["window_min_width"], UI_CONFIG["window_min_height"])
        self.resize(1280, 820)
        ico = BASE_DIR / "icons" / "app.ico"
        if ico.exists():
            self.setWindowIcon(QIcon(str(ico)))
        self.setAcceptDrops(True)

    def _setup_ui(self):
        central = QWidget()
        central.setObjectName("root")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.sidebar = Sidebar()
        root.addWidget(self.sidebar)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)

        # update banner (hidden until needed)
        self._banner = QFrame()
        self._banner.setObjectName("updateBanner")
        bl = QHBoxLayout(self._banner)
        bl.setContentsMargins(20, 8, 12, 8)
        self._banner_label = QLabel()
        bl.addWidget(self._banner_label, 1)
        self._banner_get = QPushButton(tr("upd.download"))
        self._banner_get.setProperty("variant", "primary")
        self._banner_get.clicked.connect(self._open_update)
        self._banner_later = QPushButton(tr("common.later"))
        self._banner_later.setProperty("variant", "ghost")
        self._banner_later.clicked.connect(self._banner.hide)
        bl.addWidget(self._banner_get)
        bl.addWidget(self._banner_later)
        self._banner.hide()
        right.addWidget(self._banner)

        right.addWidget(self._build_top_bar())

        self.chat = ChatArea()
        right.addWidget(self.chat, 1)

        self.composer = MessageInput()
        right.addWidget(self.composer)

        self.status = ResourceMonitor()
        right.addWidget(self.status)

        root.addLayout(right, 1)
        self.toast = Toast(central)
        self._refresh_top_icons()

    def _build_top_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("topBar")
        bar.setFixedHeight(56)
        h = QHBoxLayout(bar)
        h.setContentsMargins(14, 0, 14, 0)
        h.setSpacing(8)

        self._toggle_btn = QPushButton()
        self._toggle_btn.setProperty("variant", "icon")
        self._toggle_btn.setFixedSize(38, 38)
        self._toggle_btn.setToolTip(tr("top.toggle_sidebar"))
        self._toggle_btn.clicked.connect(self._toggle_sidebar)
        h.addWidget(self._toggle_btn)

        self._title = ElidedLabel("")
        self._title.setProperty("role", "h2")
        h.addWidget(self._title, 1)

        self._badge = QLabel("")
        self._badge.setObjectName("backendBadge")
        self._badge.hide()
        h.addWidget(self._badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self._model_chip = QPushButton()
        self._model_chip.setObjectName("modelChip")
        self._model_chip.setCursor(Qt.CursorShape.PointingHandCursor)
        self._model_chip.clicked.connect(self._open_model_manager)
        h.addWidget(self._model_chip, 0, Qt.AlignmentFlag.AlignVCenter)

        self._more_btn = QPushButton()
        self._more_btn.setProperty("variant", "icon")
        self._more_btn.setFixedSize(38, 38)
        self._more_btn.setToolTip(tr("top.more"))
        self._more_btn.clicked.connect(self._show_more_menu)
        h.addWidget(self._more_btn)
        return bar

    def _refresh_top_icons(self):
        c = self._theme.colors
        self._toggle_btn.setIcon(icon("panel", str(c["text_2"]), 19))
        self._more_btn.setIcon(icon("sliders", str(c["text_2"]), 19))
        self._model_chip.setIcon(icon("cube", str(c["text_2"]), 16))

    def _setup_shortcuts(self):
        def add(seq, fn):
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(fn)
        add("Ctrl+N", self._on_new_chat)
        add("Ctrl+M", self._open_model_manager)
        add("Ctrl+,", self._open_settings)
        add("Ctrl+B", self._toggle_sidebar)
        add("Ctrl+Shift+T", self._cycle_theme)
        add("Ctrl+Q", self.close)
        add("Esc", self._on_stop)

    def _setup_connections(self):
        s = self.sidebar
        s.new_chat_requested.connect(self._on_new_chat)
        s.conversation_selected.connect(self._on_select_conversation)
        s.conversation_deleted.connect(self._on_delete_conversation)
        s.conversation_renamed.connect(self._on_rename_conversation)
        s.models_requested.connect(self._open_model_manager)
        s.settings_requested.connect(self._open_settings)
        s.theme_toggle_requested.connect(self._cycle_theme)
        self.composer.send_requested.connect(self._on_send)
        self.composer.stop_requested.connect(self._on_stop)
        self.composer.notice.connect(self.toast.show_message)
        self.chat.suggestion_clicked.connect(self._on_suggestion)
        self.chat.choose_model_requested.connect(self._open_model_manager)
        self._theme.theme_changed.connect(self._on_theme_changed)

        # Download results are announced even when the manager window is closed.
        self._download_event = _Bridge(self)
        self._download_event.message.connect(self.toast.show_message)
        self._dl_token = self._models.subscribe(on_complete=self._on_download_event)

    def _on_download_event(self, model_id: str, ok: bool, message: str):
        name = AVAILABLE_MODELS.get(model_id, {}).get("name", model_id)
        if ok:
            self._download_event.message.emit(tr("mm.download_done", name=name))
        elif "cancel" not in message.lower():
            self._download_event.message.emit(tr("mm.download_failed", msg=message))

    # ── theme ────────────────────────────────────────────────────

    def showEvent(self, event):
        super().showEvent(event)
        apply_titlebar(self, self._theme.resolved)

    def _on_theme_changed(self, resolved: str):
        apply_titlebar(self, resolved)
        self._refresh_top_icons()
        self.sidebar.set_theme_mode(
            self._settings.settings.ui.theme,
            tr("theme.toggle", name=tr(f"theme.{self._settings.settings.ui.theme}")))

    def _cycle_theme(self):
        ui = self._settings.settings.ui
        current = ui.theme if ui.theme in THEME_ORDER else "system"
        nxt = THEME_ORDER[(THEME_ORDER.index(current) + 1) % len(THEME_ORDER)]
        self._settings.update_ui(theme=nxt)
        self._theme.apply(nxt, ui.language, ui.font_size)
        self.toast.show_message(tr("theme.toggle", name=tr(f"theme.{nxt}")), 1600)

    # ── hardware / model state ───────────────────────────────────

    def _on_hardware_detected(self, info_obj):
        if info_obj is None:
            return
        try:
            self.status.setToolTip(self._engine.hardware.get_status_text())
        except Exception:
            pass
        self._update_model_ui()

    def _model_name(self, model_id: str) -> str:
        return AVAILABLE_MODELS.get(model_id, {}).get("name", model_id)

    def _update_model_ui(self):
        loaded = self._engine.is_model_loaded and not self._loading_model
        model_id = self._engine.active_model_id
        name = self._model_name(model_id) if loaded else ""

        if self._loading_model:
            self._model_chip.setText(tr("top.loading_model"))
            self._model_chip.setEnabled(False)
            self._badge.hide()
            self.status.set_state("loading", tr("status.loading"))
            self.composer.set_input_enabled(False, "input.placeholder_loading")
        elif loaded:
            st = self._engine.get_status()
            device = st.get("device") or ""
            self._model_chip.setText(name)
            self._model_chip.setEnabled(True)
            self._badge.setText(device)
            self._badge.setProperty("kind", "npu" if device == "NPU" else "")
            self._badge.style().unpolish(self._badge)
            self._badge.style().polish(self._badge)
            self._badge.setVisible(bool(device))
            self.status.set_state("generating" if self._generating else "ready",
                                  tr("status.generating") if self._generating else tr("status.ready"))
            self.composer.set_input_enabled(True)
        else:
            self._model_chip.setText(tr("top.no_model"))
            self._model_chip.setEnabled(True)
            self._badge.hide()
            self.status.set_state("idle", tr("status.no_model"))
            self.composer.set_input_enabled(False, "input.placeholder_nomodel")

        mem = self._engine.get_memory_usage() if loaded else {}
        mem_text = ""
        for key, label in (("npu_mb", "NPU"), ("vram_mb", "VRAM"), ("ram_mb", "RAM")):
            if mem.get(key, 0) > 0:
                mem_text = f"{mem[key] / 1024:.1f} GB {label}"
                break
        st = self._engine.get_status() if loaded else {}
        self.chat.set_welcome_state(name, st.get("device", ""), mem_text, loaded)

    def _auto_load_model(self):
        ai = self._settings.settings.ai
        if self._engine.is_model_loaded or not ai.auto_load_last_model:
            return
        model_id = ai.selected_model_id
        if model_id and self._models.downloader.get_model_path(model_id):
            self._load_model(model_id, quiet=True)

    def _load_model(self, model_id: str, quiet: bool = False):
        if self._generating:
            self.toast.show_message(tr("chat.busy"))
            return
        if self._loading_model:
            return
        if not self._models.downloader.get_model_path(model_id):
            self.toast.show_message(tr("model.not_downloaded"))
            return
        self._loading_model = True
        self._update_model_ui()
        self._load_thread = ModelLoadWorker(model_id, self)
        self._load_thread.finished_load.connect(lambda ok, mid, err: self._on_model_loaded(ok, mid, err, quiet))
        self._load_thread.finished.connect(self._load_thread.deleteLater)
        self._load_thread.start()

    def _on_model_loaded(self, ok: bool, model_id: str, error: str, quiet: bool):
        self._loading_model = False
        self._load_thread = None
        if ok:
            self._settings.update_ai(selected_model_id=model_id)
            self.toast.show_message(tr("model.loaded", name=self._model_name(model_id)))
        else:
            self.status.set_state("error", tr("status.error"))
            if not quiet:
                info(self, tr("model.load_failed"), error or tr("model.load_failed"), warning=True)
            else:
                self.toast.show_message(tr("model.load_failed"))
        self._update_model_ui()

    # ── conversations ────────────────────────────────────────────

    def _refresh_sidebar(self):
        self.sidebar.refresh(self._db.get_all_conversations(), self._conv_id)
        self.sidebar.set_theme_mode(
            self._settings.settings.ui.theme,
            tr("theme.toggle", name=tr(f"theme.{self._settings.settings.ui.theme}")))

    def _show_current(self):
        """Show either the welcome screen or the active conversation."""
        self.chat.clear_messages()
        if not self._conv_id:
            self._title.setText("")
            self.chat.show_welcome(True)
            self.composer.focus_input()
            return
        conv = self._db.get_conversation(self._conv_id)
        if conv is None:
            self._conv_id = None
            self._show_current()
            return
        self._title.setText(conv.title or "")
        show_time = self._settings.settings.ui.show_timestamps
        messages = self._db.get_messages(self._conv_id)
        self._conv_has_messages = bool(messages)
        for m in messages:
            self.chat.add_message(
                m.role, m.content, _local(m.created_at), m.attachments or [],
                show_time, self._model_name(m.model_id) if m.role == "assistant" and m.model_id else "")
        if not messages:
            self.chat.show_welcome(True)
        self.chat.scroll_to_bottom()
        self.composer.focus_input()

    def _guard_busy(self) -> bool:
        if self._generating:
            self.toast.show_message(tr("chat.busy"))
            return True
        return False

    def _on_new_chat(self):
        if self._guard_busy():
            return
        self._conv_id = None
        self._conv_has_messages = False
        self.sidebar.set_active(None)
        self._show_current()

    def _on_select_conversation(self, conv_id: str):
        if self._guard_busy() or conv_id == self._conv_id:
            return
        self._conv_id = conv_id
        self.sidebar.set_active(conv_id)
        self._show_current()

    def _on_delete_conversation(self, conv_id: str):
        if self._generating and conv_id == self._conv_id:
            self.toast.show_message(tr("chat.busy"))
            return
        self._db.delete_conversation(conv_id)
        if conv_id == self._conv_id:
            self._conv_id = None
            self._show_current()
        self._refresh_sidebar()

    def _on_rename_conversation(self, conv_id: str, title: str):
        self._db.update_conversation(conv_id, title=title)
        if conv_id == self._conv_id:
            self._title.setText(title)
        self._refresh_sidebar()

    # ── sending ──────────────────────────────────────────────────

    def _on_suggestion(self, text: str):
        if not self._engine.is_model_loaded:
            self.toast.show_message(tr("model.need_model"))
            return
        self.composer.set_text(text)

    def _attachment_budget_chars(self, count: int) -> int:
        ctx = min(self._settings.settings.ai.context_length,
                  AVAILABLE_MODELS.get(self._engine.active_model_id, {}).get("context_length", 4096))
        # leave about half of the context for the question and the answer
        return max(1500, int(ctx * 0.5 * 2.6 / max(1, count)))

    def _on_send(self, text: str, files: list):
        if self._generating or self._loading_model:
            return
        if not self._engine.is_model_loaded:
            self.toast.show_message(tr("model.need_model"))
            return

        attachments = []
        if files:
            QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                budget = self._attachment_budget_chars(len(files))
                for path in files:
                    attachments.append({
                        "name": Path(path).name,
                        "text": self._files.prepare_for_llm(path, max_chars=budget),
                    })
            finally:
                QGuiApplication.restoreOverrideCursor()

        # Create the conversation lazily so "New chat" never leaves empty
        # chats behind in the list.
        if self._conv_id is None:
            conv = self._db.create_conversation(
                title=tr("sidebar.new_title"), model_id=self._engine.active_model_id)
            self._conv_id = conv.id
        if not self._conv_has_messages:
            seed = text or (attachments[0]["name"] if attachments else "")
            self._db.auto_title_conversation(self._conv_id, seed)
            self._conv_has_messages = True
            conv = self._db.get_conversation(self._conv_id)
            self._title.setText(conv.title if conv else "")

        msg = self._db.add_message(self._conv_id, "user", text, attachments=attachments)
        show_time = self._settings.settings.ui.show_timestamps
        self.chat.add_message("user", text, _local(msg.created_at), attachments, show_time)
        self._refresh_sidebar()
        self._start_generation(self._build_history(self._conv_id))

    def _build_history(self, conv_id: str) -> list:
        conv = self._db.get_conversation(conv_id)
        prompt = (self._settings.settings.ai.system_prompt.strip()
                  or (conv.system_prompt if conv and conv.system_prompt else "")
                  or DEFAULT_SYSTEM_PROMPT)
        history = [{"role": "system", "content": prompt}]
        for m in self._db.get_messages(conv_id):
            if m.role not in ("user", "assistant") or not (m.content or m.attachments):
                continue
            content = m.content or ""
            if m.role == "user" and m.attachments:
                files = "\n\n".join(a.get("text", "") for a in m.attachments if isinstance(a, dict))
                # files first, the question last: if the context overflows,
                # the question is what survives
                content = (files + "\n\n" + content).strip()
            history.append({"role": m.role, "content": content})
        return history

    def _start_generation(self, messages: list):
        self._generating = True
        self._stream_text = ""
        self._stream_dirty = False
        self.composer.set_generating(True)
        self._update_model_ui()
        self._assistant_widget = self.chat.add_message(
            "assistant", "", datetime.now(), model_name=self._model_name(self._engine.active_model_id),
            show_time=self._settings.settings.ui.show_timestamps)
        self.chat.scroll_to_bottom()

        self._gen_thread = GenerationThread(self._engine, messages, self)
        self._gen_thread.token.connect(self._on_token)
        self._gen_thread.finished_gen.connect(self._on_generation_finished)
        self._gen_thread.finished.connect(self._gen_thread.deleteLater)
        self._flush_timer.start()
        self._gen_thread.start()

    def _on_token(self, piece: str):
        self._stream_text += piece
        self._stream_dirty = True

    def _flush_stream(self):
        # Re-rendering markdown on every token is wasteful; batch it.
        if self._stream_dirty and self._assistant_widget is not None:
            self._stream_dirty = False
            self._assistant_widget.set_text(self._stream_text)

    def _on_stop(self):
        if self._generating and self._gen_thread is not None:
            self._gen_thread.stop()

    def _on_generation_finished(self, text: str, seconds: float, chunks: int, status: str, error: str):
        self._flush_timer.stop()
        widget = self._assistant_widget
        self._assistant_widget = None
        self._gen_thread = None
        self._generating = False

        if widget is not None:
            widget.set_text(text)
            stats = ""
            if status != "error" and seconds > 0 and chunks:
                stats = tr("chat.stats", tps=chunks / seconds, secs=seconds)
            widget.finish(stats)
            if status == "error":
                widget.show_error(error or tr("common.error"))

        # Partial replies of a stopped generation are kept. Errors are shown
        # in the bubble but never stored as if the model had said them.
        if text.strip() and self._conv_id:
            try:
                self._db.add_message(
                    self._conv_id, "assistant", text,
                    model_id=self._engine.active_model_id,
                    tokens_used=chunks, latency_ms=seconds * 1000)
            except Exception as e:
                logger.error(f"Could not save reply: {e}")

        if status == "stopped":
            self.toast.show_message(tr("chat.stopped"), 1800)
        self.composer.set_generating(False)
        self._update_model_ui()
        self._refresh_sidebar()
        self.composer.focus_input()

    # ── menu / dialogs ───────────────────────────────────────────

    def _toggle_sidebar(self):
        self.sidebar.setVisible(not self.sidebar.isVisible())

    def _show_more_menu(self):
        menu = QMenu(self)
        entries = [
            (tr("menu.models"), self._open_model_manager),
            (tr("menu.import"), self._on_import),
            (tr("menu.export"), self._on_export),
            (tr("menu.updates"), lambda: self._check_updates(manual=True)),
            (tr("menu.about"), self._show_about),
            (None, None),
            (tr("menu.settings"), self._open_settings),
            (tr("menu.quit"), self.close),
        ]
        for label, fn in entries:
            if label is None:
                menu.addSeparator()
            else:
                action = QAction(label, menu)
                action.triggered.connect(fn)
                menu.addAction(action)
        menu.exec(self._more_btn.mapToGlobal(self._more_btn.rect().bottomLeft()))

    def _open_model_manager(self):
        if self._loading_model:
            return
        dialog = ModelManagerWindow(self, self._engine.active_model_id if self._engine.is_model_loaded else "")
        dialog.model_selected.connect(self._load_model)
        dialog.open()

    def _open_settings(self):
        dialog = SettingsWindow(self)
        dialog.settings_saved.connect(self._on_settings_saved)
        dialog.update_check_requested.connect(lambda: self._check_updates(manual=True, source=dialog))
        dialog.exec()

    def _on_settings_saved(self, reload_needed: bool):
        ui = self._settings.settings.ui
        i18n.set_language(ui.language)
        self._theme.apply(ui.theme, ui.language, ui.font_size)
        if reload_needed:
            if self._generating:
                self.toast.show_message(tr("chat.busy"))
            self.reload_requested.emit()
            return
        if not self._generating:
            self._show_current()

    def _show_about(self):
        info(self, tr("about.title"),
             f"{APP_NAME} {APP_VERSION}\n\n{tr('about.body', author=APP_AUTHOR)}")

    # ── updates ──────────────────────────────────────────────────

    def _check_updates(self, manual: bool, source=None):
        worker = UpdateWorker(self)
        worker.done.connect(lambda result: self._on_update_result(result, manual, source))
        worker.finished.connect(worker.deleteLater)
        self._update_worker = worker
        if source is not None:
            source.set_update_status(tr("upd.checking"))
        worker.start()

    def _on_update_result(self, result: UpdateInfo, manual: bool, source=None):
        if source is not None:
            try:
                source.set_update_status(tr("st.check_now"))
            except RuntimeError:
                pass
        if result.available:
            self._update_url = result.url
            self._banner_label.setText(tr("upd.available", v=result.latest_version))
            self._banner.show()
        elif manual:
            self.toast.show_message(tr("upd.failed") if result.error else tr("upd.up_to_date"))

    def _open_update(self):
        if self._update_url:
            webbrowser.open(self._update_url)

    # ── import / export ──────────────────────────────────────────

    def _on_export(self):
        if not self._conv_id or not self._conv_has_messages:
            self.toast.show_message(tr("io.nothing_to_export"))
            return
        data = self._db.export_conversation(self._conv_id)
        if not data:
            return
        title = data["conversation"].get("title", "chat")
        path, _ = QFileDialog.getSaveFileName(
            self, tr("io.export_title"), f"{_safe_filename(title)}.json", tr("io.json_filter"))
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2, default=str)
            self.toast.show_message(tr("io.exported"))
        except OSError as e:
            info(self, tr("common.error"), str(e), warning=True)

    def _on_import(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("io.import_title"), "", tr("io.json_filter"))
        imported = 0
        for path in paths:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                continue
            # accept one export, a list of exports, or {"conversations": [...]}
            if isinstance(data, dict) and isinstance(data.get("conversations"), list):
                data = data["conversations"]
            items = data if isinstance(data, list) else [data]
            for item in items:
                if self._db.import_conversation(item):
                    imported += 1
        if imported:
            self._refresh_sidebar()
            self.toast.show_message(tr("io.imported", n=imported))
        elif paths:
            info(self, tr("io.import_title"), tr("io.import_failed"), warning=True)

    # ── drag & drop ──────────────────────────────────────────────

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.composer.add_files(paths)
            event.acceptProposedAction()

    # ── misc ─────────────────────────────────────────────────────

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.toast.reposition()

    def closeEvent(self, event):
        if self._generating:
            if not confirm(self, tr("close.generating_title"), tr("close.generating_text"),
                           tr("menu.quit"), danger=True):
                event.ignore()
                return
        self._models.unsubscribe(self._dl_token)
        if self._gen_thread is not None:
            self._gen_thread.stop()
            self._gen_thread.wait(8000)
        if self._load_thread is not None:
            self._load_thread.wait(30000)
        if not self.keep_model_on_close:
            try:
                self._engine.unload_model()
            except Exception as e:
                logger.error(f"Unload on exit failed: {e}")
        super().closeEvent(event)


class _Bridge(QObject):
    """Carries a message from a non-UI thread to the toast."""
    message = Signal(str)

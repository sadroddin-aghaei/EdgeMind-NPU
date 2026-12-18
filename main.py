"""
EdgeMind NPU - Application Entry Point
Launch the desktop AI assistant.

Copyright (c) 2026 Sadroddin Aghaei. All rights reserved.
"""

import sys
import os
import logging
from pathlib import Path

# Ensure src is in the path
sys.path.insert(0, str(Path(__file__).parent))


def setup_logging():
    """Configure application logging."""
    from src.config import LOGS_DIR

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / "edgemind.log"

    # In windowed (frozen) builds sys.stdout is None; only attach a
    # console handler when a real stream is available.
    handlers = [logging.FileHandler(log_file, encoding='utf-8')]
    if sys.stdout is not None or sys.stderr is not None:
        handlers.append(logging.StreamHandler(sys.stdout or sys.stderr))

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
    )


def _console_print(message: str):
    """Print to the console if one exists; never crash in windowed mode."""
    try:
        stream = sys.stdout or sys.stderr
        if stream is None:
            return
        print(message, file=stream)
    except (OSError, ValueError, UnicodeEncodeError):
        pass


def check_dependencies():
    """Check if required dependencies are installed."""
    missing = []

    required = {
        'PySide6': 'PySide6',
        'psutil': 'psutil',
        'requests': 'requests',
        'sqlalchemy': 'sqlalchemy',
        'markdown': 'markdown',
    }

    optional = {
        'llama_cpp': 'llama-cpp-python',
        'openvino': 'openvino',
        'openvino_genai': 'openvino-genai',
        'PyPDF2': 'PyPDF2',
        'docx': 'python-docx',
        'PIL': 'Pillow',
    }

    for module, package in required.items():
        try:
            __import__(module)
        except ImportError:
            missing.append(package)

    for module, package in optional.items():
        try:
            __import__(module)
        except ImportError:
            logging.warning(f"Optional dependency not installed: {package}")

    if missing:
        _console_print("=" * 60)
        _console_print("Missing required dependencies:")
        for pkg in missing:
            _console_print(f"   - {pkg}")
        _console_print("\nInstall with:")
        _console_print(f"   pip install {' '.join(missing)}")
        _console_print("=" * 60)
        return False

    return True


def _set_windows_app_id():
    """Give the process its own taskbar identity (correct icon grouping)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "SadroddinAghaei.EdgeMindNPU")
    except Exception:
        pass


def _install_excepthook(logger):
    def hook(exc_type, exc, tb):
        logger.critical("Unhandled exception", exc_info=(exc_type, exc, tb))
        sys.__excepthook__(exc_type, exc, tb)
    sys.excepthook = hook


def _load_qt_translations(app, language: str):
    """Translate Qt's own strings (context menus, file dialogs)."""
    try:
        from PySide6.QtCore import QLibraryInfo, QTranslator
        translator = QTranslator(app)
        path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if translator.load(f"qtbase_{language}", path):
            app.installTranslator(translator)
            app._qt_translator = translator      # keep a reference
    except Exception as e:
        logging.getLogger(__name__).debug(f"Qt translations unavailable: {e}")


def main():
    """Main application entry point."""
    setup_logging()
    logger = logging.getLogger(__name__)
    _install_excepthook(logger)

    from src.config import (
        APP_NAME, APP_VERSION, APP_DATA_DIR, MODELS_DIR, CACHE_DIR, EXPORTS_DIR, LOGS_DIR, BASE_DIR,
    )

    logger.info("=" * 60)
    logger.info(f"{APP_NAME} v{APP_VERSION} Starting...")
    logger.info(f"Python: {sys.version}")
    logger.info(f"Platform: {sys.platform}")
    logger.info("=" * 60)

    if not check_dependencies():
        sys.exit(1)

    for d in [APP_DATA_DIR, MODELS_DIR, CACHE_DIR, EXPORTS_DIR, LOGS_DIR]:
        d.mkdir(parents=True, exist_ok=True)

    try:
        from src.database.db_manager import DatabaseManager
        DatabaseManager()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        sys.exit(1)

    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication

        _set_windows_app_id()
        app = QApplication(sys.argv)
        app.setApplicationName(APP_NAME)
        app.setOrganizationName("Sadroddin Aghaei")
        app.setApplicationVersion(APP_VERSION)
        ico = BASE_DIR / "icons" / "app.ico"
        if ico.exists():
            app.setWindowIcon(QIcon(str(ico)))

        from src.ui import i18n
        from src.ui.styles import ThemeManager
        from src.utils.settings import SettingsManager

        ui = SettingsManager().settings.ui
        i18n.set_language(ui.language)
        _load_qt_translations(app, ui.language)
        ThemeManager().apply(ui.theme, ui.language, ui.font_size)

        from src.ui.main_window import MainWindow

        state = {"window": None}

        def create_window():
            window = MainWindow()
            window.reload_requested.connect(lambda: QTimer.singleShot(0, reload_window))
            window.show()
            state["window"] = window

        def reload_window():
            """Language changed: rebuild the UI but keep the loaded model."""
            old = state["window"]
            old.keep_model_on_close = True
            app.setQuitOnLastWindowClosed(False)
            old.close()
            old.deleteLater()
            settings_ui = SettingsManager().settings.ui
            i18n.set_language(settings_ui.language)
            ThemeManager().apply(settings_ui.theme, settings_ui.language, settings_ui.font_size)
            create_window()
            app.setQuitOnLastWindowClosed(True)

        create_window()
        logger.info("Application window displayed")

        exit_code = app.exec()
        logger.info(f"Application exiting with code: {exit_code}")
        sys.exit(exit_code)

    except ImportError as e:
        logger.error(f"Failed to import PySide6: {e}")
        _console_print("\nPySide6 is required. Install with:\n   pip install PySide6")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Application error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()

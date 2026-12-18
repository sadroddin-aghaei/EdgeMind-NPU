"""Test setup: keep all app data in a throw-away folder and run Qt headless."""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="edgemind-test-")
os.environ["APPDATA"] = _tmp                      # config.APP_DATA_DIR
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

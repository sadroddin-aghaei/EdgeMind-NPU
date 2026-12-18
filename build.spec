# -*- mode: python ; coding: utf-8 -*-
# EdgeMind NPU - PyInstaller Build Specification
# Run with: pyinstaller build.spec --noconfirm

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

block_cipher = None

# Project root
ROOT = Path(os.path.abspath(SPEC)).parent


def optional_collect(package):
    """Bundle a package with all its DLLs/plugins if it is installed.

    llama.cpp and OpenVINO ship native libraries (and OpenVINO its device
    plugins - CPU / GPU / NPU) that PyInstaller does not always find on its
    own; collecting them avoids a build that starts but cannot load models.
    """
    try:
        return collect_all(package)
    except Exception as exc:  # package not installed
        print(f"[build.spec] skipping optional package {package}: {exc}")
        return [], [], []


datas, binaries, hiddenimports = [], [], []
for pkg in ("llama_cpp", "openvino", "openvino_genai", "openvino_tokenizers"):
    d, b, h = optional_collect(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# App resources used at runtime through src.config.BASE_DIR
for folder in ("icons", "assets"):
    if (ROOT / folder).exists():
        datas.append((str(ROOT / folder), folder))

hiddenimports += [
    'PySide6.QtWidgets',
    'PySide6.QtCore',
    'PySide6.QtGui',
    'PySide6.QtSvg',
    'psutil',
    'requests',
    'sqlalchemy',
    'sqlalchemy.sql.default_comparator',
    'sqlalchemy.dialects.sqlite',
    'PyPDF2',
    'docx',
    'PIL',
    'markdown',
    'markdown.extensions.tables',
    'markdown.extensions.sane_lists',
]

a = Analysis(
    [str(ROOT / 'main.py')],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'numpy.testing',
        'pytest',
        'PySide6.QtWebEngineCore',
        'PySide6.QtWebEngineWidgets',
        'PySide6.Qt3DCore',
        'PySide6.QtQuick',
        'PySide6.QtQml',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='EdgeMindNPU',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,           # UPX corrupts Qt / OpenVINO DLLs and triggers antivirus false positives
    console=False,       # No console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / 'icons' / 'app.ico') if (ROOT / 'icons' / 'app.ico').exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name='EdgeMindNPU',
)

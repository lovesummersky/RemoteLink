# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the single-file RemoteLink Windows executable."""
import os
from pathlib import Path

ROOT = Path(SPECPATH).parent

# Bundle data files with their source-relative paths preserved so that
# resource_path() can locate them under sys._MEIPASS at runtime.
datas = []
for rel in ("host/templates", "host/static", "mobile"):
    src = ROOT / rel
    datas.append((str(src), rel))

block_cipher = None

a = Analysis(
    [str(ROOT / "bootstrap.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "flask", "flask.json", "flask.json.provider",
        "qrcode", "qrcode.image.pil", "qrcode.image.styledpil",
        "PIL", "PIL.Image", "PIL.ImageDraw",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "pandas", "scipy"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="RemoteLink",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,          # keep console for diagnostics; flip to False for GUI-only
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "build" / "app.ico") if (ROOT / "build" / "app.ico").exists() else None,
)

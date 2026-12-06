# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the all-in-one RemoteLink installer.

Embeds the main RemoteLink.exe as a data file so the installer is a true
single file: run it -> installs RustDesk + Tailscale -> releases and launches
the main app.
"""
from pathlib import Path

ROOT = Path(SPECPATH).parent

datas = []
main_exe = ROOT / "dist" / "RemoteLink.exe"
if main_exe.exists():
    # Embed at bundle root so installer.py can find sys._MEIPASS/RemoteLink.exe
    datas.append((str(main_exe), "."))

a = Analysis(
    [str(ROOT / "installer.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["numpy", "pandas", "scipy", "flask", "qrcode", "PIL"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=None,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=None)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="RemoteLink-Setup",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,          # GUI installer, no console
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "build" / "app.ico") if (ROOT / "build" / "app.ico").exists() else None,
)

#!/usr/bin/env python3
"""RemoteLink bootstrap: install dependencies, verify binaries, launch the app."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def banner() -> None:
    print(r"""
  ____                    _     _       ____
 |  _ \ ___  __ _ ___ ___| |   (_)_ __ |  _ \ ___  ___  ___  _   _
 | |_) / _ \/ _` / __/ __| |   | | '_ \| |_) / _ \/ __|/ _ \| | | |
 |  _ <  __/ (_| \__ \__ \ |___| | | | |  _ <  __/\__ \ (_) | |_| |
 |_| \_\___|\__,_|___/___/_____|_|_| |_|_| \_\___||___/\___/ \__, |
                                                              |___/
  RustDesk x Tailscale · 一键远程链接
""")


def ensure_deps() -> None:
    missing = []
    for module, package in (("flask", "Flask"), ("qrcode", "qrcode[pil]"), ("PIL", "pillow")):
        try:
            __import__(module)
        except ImportError:
            missing.append(package)
    if not missing:
        return
    print("[*] 正在安装依赖: " + ", ".join(missing))
    subprocess.check_call([sys.executable, "-m", "pip", "install"] + missing)


def detect_binaries() -> None:
    from host.utils import which, IS_WINDOWS, IS_MACOS
    rd = which("rustdesk")
    ts = which("tailscale")
    print(f"[*] RustDesk:  {rd or '未检测到'}")
    print(f"[*] Tailscale: {ts or '未检测到'}")
    if not rd or not ts:
        print("\n[!] 部分组件未安装，请参考 README.md 的『安装依赖』章节。")
        print("    应用仍可启动，但对应功能会显示未就绪。\n")


def main() -> None:
    banner()
    ensure_deps()
    detect_binaries()
    print("[*] 启动 RemoteLink 服务 ...\n")
    from host.app import main as app_main
    app_main()


if __name__ == "__main__":
    main()

"""
RemoteLink 一键合并安装器
=========================
双击一个 exe，自动把 RustDesk + Tailscale + RemoteLink 三件套装好。

策略：
  1. 检测已安装的组件，跳过已装项
  2. 优先用 winget 静默安装（Win10 2004+ / Win11 自带）
  3. winget 不可用时，下载官方在线安装包静默安装
  4. 全部完成后启动 RemoteLink 主程序

本文件会被 PyInstaller 打包成 RemoteLink-一键安装.exe
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox

IS_WINDOWS = sys.platform == "win32"

# ---------------------------------------------------------------- 组件定义
COMPONENTS = [
    {
        "key": "rustdesk",
        "name": "RustDesk 远程控制",
        "winget": "RustDesk.RustDesk",
        "url": "https://github.com/rustdesk/rustdesk/releases/latest/download/rustdesk-x86_64.exe",
        "silent": ["/S"],
        "detect": ["rustdesk.exe", "RustDesk.exe"],
        "paths": [
            os.path.expandvars(r"%ProgramFiles%\RustDesk\rustdesk.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\RustDesk\rustdesk.exe"),
            os.path.expandvars(r"%LOCALAPPDATA%\RustDesk\rustdesk.exe"),
        ],
    },
    {
        "key": "tailscale",
        "name": "Tailscale 加密组网",
        "winget": "Tailscale.Tailscale",
        "url": "https://pkgs.tailscale.com/stable/tailscale-setup-latest.exe",
        "silent": ["/quiet", "/norestart"],
        "detect": ["tailscale.exe", "tailscale-ipn.exe"],
        "paths": [
            os.path.expandvars(r"%ProgramFiles%\Tailscale\tailscale.exe"),
            os.path.expandvars(r"%ProgramFiles (x86)\Tailscale\tailscale.exe"),
        ],
    },
]


def find_on_path(names: list[str]) -> str | None:
    """Search PATH for any of the given executable names."""
    for name in names:
        which = "where" if IS_WINDOWS else "which"
        try:
            r = subprocess.run(
                [which, name], capture_output=True, text=True, timeout=8
            )
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip().splitlines()[0].strip()
        except Exception:
            pass
    return None


def is_installed(comp: dict) -> str | None:
    """Return installed exe path or None."""
    for p in comp["paths"]:
        if p and os.path.isfile(p):
            return p
    return find_on_path(comp["detect"])


def run(cmd: list[str], timeout: int = 300) -> tuple[int, str]:
    """Run a command, return (returncode, combined output)."""
    try:
        r = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
        )
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return -1, "超时"
    except Exception as e:
        return -1, str(e)


def has_winget() -> bool:
    rc, _ = run(["winget", "--version"], timeout=15)
    return rc == 0


def install_via_winget(comp: dict, log) -> bool:
    log(f"  尝试 winget 安装 {comp['name']} ...")
    rc, out = run([
        "winget", "install", "-e", "--id", comp["winget"],
        "--accept-source-agreements", "--accept-package-agreements",
        "--silent",
    ], timeout=600)
    if rc == 0:
        log(f"  ✓ winget 安装成功")
        return True
    log(f"  winget 返回 {rc}: {out[-200:]}")
    return False


def install_via_download(comp: dict, log) -> bool:
    """Fallback: download official online installer and run silently."""
    import tempfile
    import urllib.request
    log(f"  下载官方安装包 ...")
    tmpdir = tempfile.gettempdir()
    exe_path = os.path.join(tmpdir, f"rl-install-{comp['key']}.exe")
    try:
        req = urllib.request.Request(comp["url"], headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as resp, open(exe_path, "wb") as f:
            total = int(resp.headers.get("Content-Length", 0))
            done = 0
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
        log(f"  下载完成 ({done // 1024 // 1024} MB)，静默安装 ...")
        rc, out = run([exe_path] + comp["silent"], timeout=600)
        try:
            os.remove(exe_path)
        except Exception:
            pass
        if rc == 0 or is_installed(comp):
            log(f"  ✓ 官方安装包安装成功")
            return True
        log(f"  安装返回 {rc}: {out[-200:]}")
        return is_installed(comp) is not None
    except Exception as e:
        log(f"  下载/安装失败: {e}")
        return False


def install_component(comp: dict, log) -> bool:
    path = is_installed(comp)
    if path:
        log(f"  ✓ 已安装: {path}")
        return True
    log(f"  未检测到 {comp['name']}，开始安装 ...")
    if has_winget():
        if install_via_winget(comp, log) and is_installed(comp):
            return True
        # winget 声称成功但没检测到，仍算装了（可能是 PATH 未刷新）
    return install_via_download(comp, log)


def launch_remotelink(log):
    """Release the embedded main exe (if any) and launch it."""
    import shutil
    import tempfile

    embedded = None
    # 1) Embedded inside the PyInstaller bundle (true single-file installer)
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidate = Path(sys._MEIPASS) / "RemoteLink.exe"
        if candidate.exists():
            # Copy out of the temp bundle to a persistent location so it
            # survives after the installer exits.
            target_dir = Path(os.path.expandvars(r"%LOCALAPPDATA%")) / "RemoteLink"
            try:
                target_dir.mkdir(parents=True, exist_ok=True)
                embedded = target_dir / "RemoteLink.exe"
                shutil.copy2(candidate, embedded)
                log(f"  已释放主程序到: {embedded}")
            except Exception:
                embedded = candidate

    # 2) Loose file next to the installer (fallback)
    if embedded is None:
        base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
        for cand in (base / "RemoteLink.exe", base / "dist" / "RemoteLink.exe"):
            if cand.exists():
                embedded = cand
                break

    if embedded and embedded.exists():
        log(f"  启动 RemoteLink: {embedded}")
        try:
            subprocess.Popen([str(embedded)], cwd=str(embedded.parent))
            return True
        except Exception as e:
            log(f"  启动失败: {e}")
            return False
    log("  未找到 RemoteLink.exe（主程序未内嵌，也未放在同目录）")
    return False


# ---------------------------------------------------------------- GUI
class InstallerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("RemoteLink 一键安装")
        root.geometry("560x420")
        root.resizable(False, False)
        try:
            root.iconbitmap(default="")
        except Exception:
            pass

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass

        frm = ttk.Frame(root, padding=20)
        frm.pack(fill=tk.BOTH, expand=True)

        title = ttk.Label(frm, text="RemoteLink 一键安装", font=("Segoe UI", 18, "bold"))
        title.pack(anchor="w")
        sub = ttk.Label(
            frm,
            text="将自动安装 RustDesk + Tailscale，并启动 RemoteLink 控制台",
            font=("Segoe UI", 10), foreground="#64748b",
        )
        sub.pack(anchor="w", pady=(4, 16))

        self.progress = ttk.Progressbar(frm, mode="determinate", maximum=100)
        self.progress.pack(fill="x")
        self.status = ttk.Label(frm, text="准备安装...", font=("Segoe UI", 10))
        self.status.pack(anchor="w", pady=(8, 10))

        log_frame = ttk.LabelFrame(frm, text="安装日志", padding=6)
        log_frame.pack(fill=tk.BOTH, expand=True)
        self.logbox = tk.Text(log_frame, height=12, wrap="word", font=("Consolas", 9))
        self.logbox.pack(fill=tk.BOTH, expand=True, side="left")
        sb = ttk.Scrollbar(log_frame, command=self.logbox.yview)
        sb.pack(side="right", fill="y")
        self.logbox.config(yscrollcommand=sb.set)

        self.btn = ttk.Button(frm, text="开始安装", command=self.start)
        self.btn.pack(pady=(14, 0), fill="x")

        self.log_line("提示：安装过程中会弹出系统组件的安装窗口，请允许。")
        self.log_line("建议以管理员身份运行本程序。")

    def log_line(self, msg: str):
        self.logbox.insert("end", msg + "\n")
        self.logbox.see("end")
        self.root.update_idletasks()

    def set_progress(self, value: int, status: str = ""):
        self.progress["value"] = value
        if status:
            self.status["text"] = status
        self.root.update_idletasks()

    def start(self):
        self.btn.config(state="disabled")

        def worker():
            try:
                steps = len(COMPONENTS) + 2  # components + launch + done
                cur = 0

                if not IS_WINDOWS:
                    self.log_line("! 本安装器仅支持 Windows，macOS/Linux 请手动安装。")

                self.log_line("=" * 46)
                for comp in COMPONENTS:
                    cur += 1
                    self.set_progress(int(cur / steps * 100), f"安装 {comp['name']} ...")
                    self.log_line(f"[{cur}/{steps}] {comp['name']}")
                    try:
                        ok = install_component(comp, self.log_line)
                        self.log_line(f"  结果: {'成功' if ok else '失败（可稍后手动安装）'}")
                    except Exception as e:
                        self.log_line(f"  异常: {e}")

                cur += 1
                self.set_progress(int(cur / steps * 100), "启动 RemoteLink ...")
                self.log_line(f"[{cur}/{steps}] 启动主程序")
                launch_remotelink(self.log_line)

                cur += 1
                self.set_progress(100, "安装完成")
                self.log_line("=" * 46)
                self.log_line("✓ 全部完成！请在控制台设置 Tailscale Auth Key 并连接。")
                self.btn.config(state="normal", text="重新安装")
                messagebox.showinfo(
                    "安装完成",
                    "RustDesk 与 Tailscale 已安装/检测完成，RemoteLink 控制台已启动。\n\n"
                    "下一步：在控制台「设置」中填入 Tailscale Auth Key 并连接，\n"
                    "然后点「更换密码」→「生成密钥链接」，手机扫码即可连接。",
                )
            except Exception as e:
                self.log_line(f"严重错误: {e}")
                self.btn.config(state="normal")

        threading.Thread(target=worker, daemon=True).start()


def main():
    root = tk.Tk()
    InstallerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

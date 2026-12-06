"""Robust RustDesk installation detection across platforms.

Finds RustDesk even when it is installed in a non-default location, as a
portable build, via Microsoft Store, or via a package manager.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .utils import IS_MACOS, IS_WINDOWS, run_command

EXE_NAME = "rustdesk.exe" if IS_WINDOWS else "rustdesk"


def _exists(path: Optional[str | Path]) -> bool:
    return bool(path) and Path(path).exists()


def _scan_windows_registry() -> List[str]:
    """Read InstallLocation / DisplayIcon from uninstall registry keys."""
    found: List[str] = []
    try:
        import winreg  # type: ignore
    except ImportError:
        return found

    hives = [("HKLM64", winreg.HKEY_LOCAL_MACHINE), ("HKCU", winreg.HKEY_CURRENT_USER)]
    subkeys = [
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
    ]
    value_names = ("InstallLocation", "DisplayIcon", "UninstallString")
    for _, hive in hives:
        for sub in subkeys:
            base = sub
            try:
                root = winreg.OpenKey(hive, base)
            except OSError:
                continue
            try:
                count = winreg.QueryInfoKey(root)[0]
                for i in range(count):
                    try:
                        name = winreg.EnumKey(root, i)
                    except OSError:
                        continue
                    if "rustdesk" not in name.lower():
                        continue
                    try:
                        key = winreg.OpenKey(hive, base + "\\" + name)
                    except OSError:
                        continue
                    for vn in value_names:
                        try:
                            raw, _ = winreg.QueryValueEx(key, vn)
                        except OSError:
                            continue
                        if not isinstance(raw, str):
                            continue
                        raw = raw.strip().strip('"')
                        # Extract a path ending in rustdesk.exe if present
                        m = re.search(r'([A-Za-z]:\\.*?rustdesk\.exe)', raw, re.I)
                        if m:
                            found.append(m.group(1))
                        elif _exists(raw) and Path(raw).is_dir():
                            found.append(str(Path(raw) / EXE_NAME))
                        elif vn == "InstallLocation" and raw:
                            found.append(str(Path(raw) / EXE_NAME))
                    try:
                        winreg.CloseKey(key)
                    except OSError:
                        pass
            finally:
                try:
                    winreg.CloseKey(root)
                except OSError:
                    pass
    return found


def _scan_running_processes() -> List[str]:
    """Find the executable path of a running rustdesk process."""
    found: List[str] = []
    if IS_WINDOWS:
        ps = (
            "Get-Process rustdesk -ErrorAction SilentlyContinue | "
            "ForEach-Object { $_.Path }"
        )
        rc, out, _ = run_command(
            ["powershell", "-NoProfile", "-Command", ps], timeout=12
        )
        for line in out.splitlines():
            line = line.strip()
            if line.lower().endswith("rustdesk.exe"):
                found.append(line)
    else:
        rc, out, _ = run_command(["ps", "-eo", "comm="], timeout=8)
        # On Linux the CLI process name may appear while daemon is separate.
    return found


def _scan_common_paths() -> List[str]:
    """Brute-force common install directories across all drives / platforms."""
    candidates: List[str] = []
    if IS_WINDOWS:
        drives = set()
        for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            drive = f"{letter}:\\"
            if Path(drive).exists():
                drives.add(drive)
        # Include env-derived roots too
        for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "APPDATA", "USERPROFILE"):
            value = os.environ.get(env)
            if value and Path(value).exists():
                drives.add(value.rstrip("\\") + "\\")

        relative_patterns = [
            "RustDesk\\rustdesk.exe",
            "Program Files\\RustDesk\\rustdesk.exe",
            "Program Files (x86)\\RustDesk\\rustdesk.exe",
            "Programs\\RustDesk\\rustdesk.exe",
            "scoop\\apps\\rustdesk\\current\\rustdesk.exe",
            "chocolatey\\bin\\rustdesk.exe",
            "RustDesk\\bin\\rustdesk.exe",
        ]
        for root in drives:
            for rel in relative_patterns:
                candidates.append(str(Path(root) / rel))

        # Microsoft Store / WindowsApps
        for program_files in (
            os.environ.get("ProgramFiles", "C:\\Program Files"),
            os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"),
        ):
            wa = Path(program_files) / "WindowsApps"
            if wa.exists():
                try:
                    for child in wa.iterdir():
                        if "rustdesk" in child.name.lower():
                            candidates.append(str(child / "rustdesk.exe"))
                            candidates.append(str(child / "RustDesk" / "rustdesk.exe"))
                except OSError:
                    pass

        # Start-menu shortcuts
        start_dirs = [
            Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
            Path(os.environ.get("ProgramData", "C:\\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        ]
        for d in start_dirs:
            if not d.exists():
                continue
            try:
                for lnk in d.rglob("*.lnk"):
                    if "rustdesk" in lnk.name.lower():
                        ps = (
                            "$s=(New-Object -COM WScript.Shell).CreateShortcut("
                            f"'{lnk}'); $s.TargetPath"
                        )
                        rc, out, _ = run_command(
                            ["powershell", "-NoProfile", "-Command", ps], timeout=8
                        )
                        if out.strip():
                            candidates.append(out.strip())
            except OSError:
                pass
    elif IS_MACOS:
        candidates += [
            "/Applications/RustDesk.app/Contents/MacOS/rustdesk",
            str(Path.home() / "Applications" / "RustDesk.app" / "Contents" / "MacOS" / "rustdesk"),
        ]
    else:
        candidates += [
            "/usr/bin/rustdesk",
            "/usr/local/bin/rustdesk",
            "/opt/rustdesk/rustdesk",
            str(Path.home() / "rustdesk" / "rustdesk"),
            str(Path.home() / "Downloads" / "rustdesk"),
        ]
    return candidates


def find_rustdesk(configured: str = "") -> Tuple[Optional[str], Dict[str, Any]]:
    """Return (executable_path, diagnostics) using layered detection."""
    diagnostics: Dict[str, Any] = {
        "checked": [],
        "found_via": "",
        "candidates_found": [],
    }

    def record(label: str, paths: List[str]) -> Optional[str]:
        for p in paths:
            diagnostics["checked"].append({"source": label, "path": str(p)})
            if _exists(p):
                diagnostics["candidates_found"].append(str(p))
                return str(p)
        return None

    # 1) User-configured explicit path (highest priority)
    if configured:
        hit = record("manual", [configured])
        if hit:
            diagnostics["found_via"] = "manual"
            return hit, diagnostics

    # 2) PATH
    path_hit = shutil.which("rustdesk")
    if path_hit:
        diagnostics["checked"].append({"source": "PATH", "path": path_hit})
        diagnostics["candidates_found"].append(path_hit)
        diagnostics["found_via"] = "PATH"
        return path_hit, diagnostics

    # 3) Running process
    hit = record("running-process", _scan_running_processes())
    if hit:
        diagnostics["found_via"] = "running-process"
        return hit, diagnostics

    # 4) Registry
    hit = record("registry", _scan_windows_registry())
    if hit:
        diagnostics["found_via"] = "registry"
        return hit, diagnostics

    # 5) Common paths / all drives
    hit = record("common-path", _scan_common_paths())
    if hit:
        diagnostics["found_via"] = "common-path"
        return hit, diagnostics

    return None, diagnostics


def rustdesk_config_candidates() -> List[Path]:
    """All possible RustDesk config file locations (for reading the ID)."""
    paths: List[Path] = []
    if IS_WINDOWS:
        appdata = os.environ.get("APPDATA")
        local = os.environ.get("LOCALAPPDATA")
        if appdata:
            paths += [
                Path(appdata) / "RustDesk" / "config" / "RustDesk.toml",
                Path(appdata) / "RustDesk" / "RustDesk.toml",
            ]
        if local:
            paths += [
                Path(local) / "RustDesk" / "config" / "RustDesk.toml",
                Path(local) / "Programs" / "RustDesk" / "config" / "RustDesk.toml",
            ]
    elif IS_MACOS:
        paths.append(
            Path.home() / "Library" / "Application Support" / "RustDesk" / "RustDesk.toml"
        )
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
        paths.append(Path(xdg) / "RustDesk" / "RustDesk.toml")
        paths.append(Path.home() / ".rustdesk" / "RustDesk.toml")
    return paths


def extract_id(text: str) -> str:
    """Extract a RustDesk-style numeric ID from arbitrary CLI output."""
    if not text:
        return ""
    # RustDesk IDs are typically 8-10 digits; search every line, longest match.
    for line in reversed(text.splitlines()):
        matches = re.findall(r"(?<!\d)(\d{6,12})(?!\d)", line)
        if matches:
            return sorted(matches, key=len, reverse=True)[0]
    return ""

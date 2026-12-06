"""Utility helpers for RemoteLink."""
from __future__ import annotations

import base64
import hmac
import json
import os
import platform
import re
import secrets
import shutil
import string
import subprocess
import sys
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Iterable, Optional, Tuple

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


def resource_path(relative: str) -> Path:
    """Resolve a resource path both in source and in a PyInstaller bundle."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parent.parent
    return base / relative


def run_command(
    args: Iterable[str],
    timeout: int = 15,
    capture: bool = True,
) -> Tuple[int, str, str]:
    """Run a command safely without a shell. Returns (returncode, stdout, stderr)."""
    args = [str(a) for a in args]
    try:
        proc = subprocess.run(
            args,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.PIPE if capture else None,
            timeout=timeout,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return (
            proc.returncode,
            proc.stdout or "",
            proc.stderr or "",
        )
    except FileNotFoundError:
        return 127, "", f"Command not found: {args[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"Command timed out after {timeout}s: {' '.join(args)}"
    except Exception as exc:  # pragma: no cover - defensive
        return 1, "", str(exc)


def which(name: str) -> Optional[str]:
    """Locate an executable, including common install locations on Windows."""
    found = shutil.which(name)
    if found:
        return found
    if IS_WINDOWS:
        candidates = [
            Path(os.environ.get("ProgramFiles", "C:\\Program Files"))
            / name
            / f"{name}.exe",
            Path(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"))
            / name
            / f"{name}.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / name / f"{name}.exe",
        ]
        for path in candidates:
            if path.exists():
                return str(path)
    if IS_MACOS:
        candidates = [
            Path("/Applications") / f"{name}.app" / "Contents" / "MacOS" / name,
        ]
        for path in candidates:
            if path.exists():
                return str(path)
    return None


def generate_password(length: int = 10) -> str:
    """Generate a human-friendly but strong password (no ambiguous chars)."""
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def short_token(nbytes: int = 16) -> str:
    return secrets.token_urlsafe(nbytes)


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def rustdesk_config_encode(id_server: str, relay_server: str = "", api_server: str = "",
                           key: str = "") -> str:
    """Encode a RustDesk server config string (matches ServerConfig.encode())."""
    payload = {
        "host": (id_server or "").strip(),
        "relay": (relay_server or "").strip(),
        "api": (api_server or "").strip(),
        "key": (key or "").strip(),
    }
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    encoded = b64url_encode(raw)
    return encoded[::-1]  # RustDesk reverses the base64url string


def rustdesk_config_decode(shared: str) -> dict:
    """Decode a RustDesk server config string (matches ServerConfig.decode())."""
    raw = b64url_decode(shared[::-1])
    return json.loads(raw.decode("utf-8", errors="replace"))


def sign_payload(payload: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), sha256).hexdigest()[:16]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def valid_id(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9]{6,12}", value or ""))


def sanitize_hostname(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9-]", "-", value or "")
    return value.strip("-") or "remotelink"


def os_info() -> str:
    system = platform.system()
    version = platform.version()
    return f"{system} {version}".strip()

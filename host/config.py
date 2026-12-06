"""Configuration management for RemoteLink."""
from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict

APP_NAME = "RemoteLink"

DEFAULT_CONFIG: Dict[str, Any] = {
    "app": {
        "port": 8765,
        "theme": "system",          # light | dark | system
        "refresh_interval": 5,      # seconds
        "language": "zh",
    },
    "tailscale": {
        "auth_key": "",
        "enabled": True,
        "hostname_prefix": "rl-",
        "accept_dns": False,
    },
    "rustdesk": {
        "exe_path": "",             # empty => auto-detect
        "server_mode": "official",  # official | custom
        "id_server": "",
        "relay_server": "",
        "api_server": "",
        "server_key": "",
        "password": "",             # permanent password managed by RemoteLink
        "id": "",
    },
    "security": {
        "password_length": 10,
        "link_expiry_minutes": 0,   # 0 = never expire
    },
}


def _config_dir() -> Path:
    """Return the user configuration directory for RemoteLink."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = str(Path.home() / "Library" / "Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / APP_NAME


CONFIG_DIR = _config_dir()
CONFIG_FILE = CONFIG_DIR / "config.json"


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


class Config:
    """Loads and persists config.json with safe defaults."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else CONFIG_FILE
        self.data: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> None:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                self.data = _deep_merge(DEFAULT_CONFIG, raw)
            except (OSError, json.JSONDecodeError):
                # Keep defaults if the file is corrupt.
                self.data = copy.deepcopy(DEFAULT_CONFIG)
        else:
            self.data = copy.deepcopy(DEFAULT_CONFIG)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        tmp.replace(self.path)

    def get(self, *keys: str, default: Any = None) -> Any:
        node: Any = self.data
        for key in keys:
            if not isinstance(node, dict) or key not in node:
                return default
            node = node[key]
        return node

    def set(self, *keys: str, value: Any) -> None:
        if len(keys) < 2:
            raise ValueError("set() requires at least a section and a key")
        node: Dict[str, Any] = self.data
        for key in keys[:-1]:
            child = node.get(key)
            if not isinstance(child, dict):
                child = {}
                node[key] = child
            node = child
        node[keys[-1]] = value

    def public_dict(self) -> Dict[str, Any]:
        """Return a copy with secrets redacted, safe for the browser."""
        safe = copy.deepcopy(self.data)
        ts = safe.get("tailscale", {})
        if ts.get("auth_key"):
            ts["auth_key_set"] = True
            ts["auth_key"] = ""
        else:
            ts["auth_key_set"] = False
        return safe

    @property
    def config_dir(self) -> Path:
        return self.path.parent

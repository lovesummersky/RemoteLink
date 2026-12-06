"""Core orchestration: Tailscale + RustDesk integration."""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import Config
from .detect import (
    extract_id,
    find_rustdesk,
    rustdesk_config_candidates,
)
from .utils import (
    IS_MACOS,
    IS_WINDOWS,
    generate_password,
    run_command,
    sanitize_hostname,
    valid_id,
    which,
)


@dataclass
class ServiceStatus:
    name: str
    ok: bool
    message: str
    detail: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "ok": self.ok, "message": self.message, "detail": self.detail}


class RemoteLinkCore:
    """Bridges Tailscale networking and RustDesk remote desktop."""

    def __init__(self, config: Config):
        self.config = config

    # ------------------------------------------------------------------ RustDesk
    def rustdesk_path(self) -> Optional[str]:
        configured = self.config.get("rustdesk", "exe_path", default="")
        exe, diag = find_rustdesk(configured)
        if exe:
            # Cache the detected path so future calls are instant.
            self.config.set("rustdesk", "exe_path", value=exe)
            self.config.save()
        self._last_detect = diag
        return exe

    def detect_diagnostics(self) -> Dict[str, Any]:
        """Expose full detection trace for troubleshooting UI."""
        configured = self.config.get("rustdesk", "exe_path", default="")
        exe, diag = find_rustdesk(configured)
        diag["resolved"] = exe or ""
        return diag

    def rustdesk_status(self) -> ServiceStatus:
        exe = self.rustdesk_path()
        if not exe:
            checked = getattr(self, "_last_detect", {}).get("checked", [])
            return ServiceStatus(
                "RustDesk", False, "未找到 RustDesk，请先安装（可在设置里手动指定路径）",
                {"checked_count": len(checked)},
            )

        rc, out, err = run_command([exe, "--get-id"], timeout=12)
        rid = extract_id(out) or extract_id(err)
        if not valid_id(rid):
            rid = self._read_id_from_config() or rid
        if not valid_id(rid):
            return ServiceStatus(
                "RustDesk",
                False,
                "已找到 RustDesk 但读不到 ID，请先启动一次 RustDesk 并登录",
                {"exe": exe, "raw": (out + err).strip()[:200]},
            )
        self.config.set("rustdesk", "id", value=rid)
        self.config.save()
        return ServiceStatus("RustDesk", True, "RustDesk 就绪", {"id": rid, "exe": exe})

    def _rustdesk_config_dir(self) -> Optional[Path]:
        if IS_WINDOWS:
            base = os.environ.get("APPDATA")
            return Path(base) / "RustDesk" / "config" if base else None
        if IS_MACOS:
            return Path.home() / "Library" / "Application Support" / "RustDesk"
        return Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "RustDesk"

    def _read_id_from_config(self) -> str:
        for path in rustdesk_config_candidates():
            if not path.exists():
                continue
            try:
                content = path.read_text(encoding="utf-8", errors="replace")
                match = re.search(r'^\s*id\s*=\s*["\']?([0-9]{6,12})', content, re.M)
                if match:
                    return match.group(1)
            except OSError:
                pass
        return ""

    def ensure_password(self) -> str:
        """Return a working permanent password, generating one if needed."""
        password = self.config.get("rustdesk", "password", default="")
        if password:
            return password
        password = generate_password(self.config.get("security", "password_length", default=10))
        self.set_password(password)
        return password

    def set_password(self, password: str) -> bool:
        """Set RustDesk permanent password via CLI. Falls back to config file."""
        exe = self.rustdesk_path()
        ok = False
        if exe:
            rc, out, err = run_command([exe, "--password", password], timeout=15)
            ok = rc == 0 and "Done" in out
        if not ok:
            ok = self._write_password_to_config(password)
        if ok:
            self.config.set("rustdesk", "password", value=password)
            self.config.save()
        return ok

    def _write_password_to_config(self, password: str) -> bool:
        """Best-effort fallback: write plaintext password into the RustDesk config."""
        directory = self._rustdesk_config_dir()
        if not directory:
            return False
        try:
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / "RustDesk.toml"
            text = path.read_text(encoding="utf-8") if path.exists() else ""
            if re.search(r'^\s*password\s*=', text, re.M):
                text = re.sub(r'^\s*password\s*=.*$', f'password = "{password}"', text, flags=re.M)
            else:
                text = text.rstrip() + f'\npassword = "{password}"\n'
            path.write_text(text, encoding="utf-8")
            return True
        except OSError:
            return False

    def apply_server_config(self) -> bool:
        """Apply custom server settings to RustDesk via --import-config."""
        if self.config.get("rustdesk", "server_mode", default="official") != "custom":
            return True
        exe = self.rustdesk_path()
        if not exe:
            return False
        shared = self.get_server_config_string()
        path = self.config.config_dir / "rustdesk_server.txt"
        path.write_text(shared, encoding="utf-8")
        rc, out, err = run_command([exe, "--import-config", str(path)], timeout=15)
        return rc == 0

    def get_server_config_string(self) -> str:
        from .utils import rustdesk_config_encode

        return rustdesk_config_encode(
            id_server=self.config.get("rustdesk", "id_server", default=""),
            relay_server=self.config.get("rustdesk", "relay_server", default=""),
            api_server=self.config.get("rustdesk", "api_server", default=""),
            key=self.config.get("rustdesk", "server_key", default=""),
        )

    def start_rustdesk(self) -> bool:
        exe = self.rustdesk_path()
        if not exe:
            return False
        rc, _, _ = run_command([exe], timeout=5, capture=False)
        return rc == 0

    # ----------------------------------------------------------------- Tailscale
    def tailscale_path(self) -> Optional[str]:
        return which("tailscale")

    def tailscale_status(self) -> ServiceStatus:
        exe = self.tailscale_path()
        if not exe:
            return ServiceStatus("Tailscale", False, "未找到 Tailscale，请先安装")
        rc, out, err = run_command([exe, "status", "--json"], timeout=10)
        if rc != 0 and "logged out" not in err.lower():
            return ServiceStatus("Tailscale", False, "Tailscale 状态读取失败", {"raw": err.strip()[:200]})
        try:
            data = json.loads(out) if out.strip() else {}
        except json.JSONDecodeError:
            data = {}
        ip = self._extract_tailnet_ip(data)
        logged_in = bool(data.get("BackendState") in ("Running", "Idle")) or bool(ip)
        backend = data.get("BackendState", "Unknown")
        if not logged_in:
            return ServiceStatus("Tailscale", False, f"Tailscale 未登录（{backend}）", {"backend": backend})
        peers = data.get("Peer", {}) or {}
        online_peers = sum(1 for p in peers.values() if p.get("Online"))
        return ServiceStatus(
            "Tailscale",
            True,
            "Tailscale 已连接",
            {"ip": ip, "backend": backend, "peers": len(peers), "online_peers": online_peers},
        )

    @staticmethod
    def _extract_tailnet_ip(data: Dict[str, Any]) -> str:
        addresses = data.get("TailscaleIPs") or []
        if addresses:
            return addresses[0]
        self_ip = data.get("Self", {}).get("TailscaleIPs") or []
        return self_ip[0] if self_ip else ""

    def tailnet_ip(self) -> str:
        exe = self.tailscale_path()
        if not exe:
            return ""
        rc, out, _ = run_command([exe, "status", "--json"], timeout=10)
        if rc != 0:
            return ""
        try:
            return self._extract_tailnet_ip(json.loads(out))
        except json.JSONDecodeError:
            return ""

    def tailscale_up(self) -> ServiceStatus:
        exe = self.tailscale_path()
        if not exe:
            return ServiceStatus("Tailscale", False, "未找到 Tailscale，请先安装")
        auth_key = self.config.get("tailscale", "auth_key", default="")
        if not auth_key:
            return ServiceStatus("Tailscale", False, "请先在设置中填写 Tailscale Auth Key")
        prefix = self.config.get("tailscale", "hostname_prefix", default="rl-")
        hostname = sanitize_hostname(prefix + self._machine_name())
        args = [
            exe, "up",
            f"--authkey={auth_key}",
            f"--hostname={hostname}",
            "--unattended",
        ]
        if not self.config.get("tailscale", "accept_dns", default=False):
            args.append("--accept-dns=false")
        rc, out, err = run_command(args, timeout=60)
        if rc != 0:
            return ServiceStatus("Tailscale", False, f"加入 Tailnet 失败：{(err or out).strip()[:200]}")
        return self.tailscale_status()

    @staticmethod
    def _machine_name() -> str:
        import platform
        return sanitize_hostname(platform.node()[-12:] or "pc")

    def tailscale_down(self) -> ServiceStatus:
        exe = self.tailscale_path()
        if not exe:
            return ServiceStatus("Tailscale", False, "未找到 Tailscale")
        rc, out, err = run_command([exe, "down"], timeout=20)
        if rc != 0:
            return ServiceStatus("Tailscale", False, (err or out).strip()[:200])
        return ServiceStatus("Tailscale", False, "Tailscale 已断开")

    def tailscale_peers(self) -> List[Dict[str, Any]]:
        exe = self.tailscale_path()
        if not exe:
            return []
        rc, out, _ = run_command([exe, "status", "--json"], timeout=10)
        if rc != 0:
            return []
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            return []
        result = []
        for peer in (data.get("Peer") or {}).values():
            result.append({
                "name": peer.get("HostName", ""),
                "ip": (peer.get("TailscaleIPs") or [""])[0],
                "online": bool(peer.get("Online")),
                "os": peer.get("OS", ""),
            })
        return result

    # ------------------------------------------------------------- Combined view
    def snapshot(self) -> Dict[str, Any]:
        rd = self.rustdesk_status()
        ts = self.tailscale_status()
        rid = rd.detail.get("id", "") or self.config.get("rustdesk", "id", default="")
        password = self.config.get("rustdesk", "password", default="")
        ready = rd.ok and bool(rid) and bool(password)
        return {
            "ready": ready,
            "rustdesk": rd.to_dict(),
            "tailscale": ts.to_dict(),
            "id": rid,
            "password_set": bool(password),
            "tailnet_ip": ts.detail.get("ip", "") or self.tailnet_ip(),
            "server_mode": self.config.get("rustdesk", "server_mode", default="official"),
            "peers": self.tailscale_peers(),
        }

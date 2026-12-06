"""Connection link generation for RemoteLink.

Supports three link formats:
  1. Direct RustDesk connection link  -> rustdesk://<id>?password=<pwd>
  2. RustDesk server config link      -> rustdesk://config/<encoded>
  3. RemoteLink universal link        -> remotelink://p/<base64 payload>
"""
from __future__ import annotations

import io
import json
import urllib.parse
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .config import Config
from .utils import b64url_encode, rustdesk_config_encode, sign_payload, utc_now_iso


@dataclass
class LinkBundle:
    direct: str
    config: str
    universal: str
    qr_data_uri: str            # 直连码：rustdesk://ID?password=xxx（任意扫码工具可唤起 RustDesk）
    qr_universal_data_uri: str  # 万能码：remotelink://p/...（配套 App 专用）
    payload: Dict[str, Any]


class LinkBuilder:
    def __init__(self, config: Config):
        self.config = config

    def build(self, rid: str, password: str, tailnet_ip: str = "") -> LinkBundle:
        rid = (rid or "").strip()
        password = (password or "").strip()
        server_mode = self.config.get("rustdesk", "server_mode", default="official")

        # 1) Direct connection link (works with stock RustDesk on PC & phone)
        query: Dict[str, str] = {"password": password}
        if server_mode == "custom":
            relay = self.config.get("rustdesk", "relay_server", default="")
            if relay:
                query["relay"] = "true"
        direct = f"rustdesk://{rid}?{urllib.parse.urlencode(query)}"

        # 2) Server configuration link (import server settings on the phone)
        config_string = rustdesk_config_encode(
            id_server=self.config.get("rustdesk", "id_server", default=""),
            relay_server=self.config.get("rustdesk", "relay_server", default=""),
            api_server=self.config.get("rustdesk", "api_server", default=""),
            key=self.config.get("rustdesk", "server_key", default=""),
        )
        config_link = f"rustdesk://config/{config_string}"

        # 3) Universal link containing everything (for the companion decoder)
        secret = password or "remotelink"
        payload: Dict[str, Any] = {
            "v": 1,
            "id": rid,
            "pwd": password,
            "ts": tailnet_ip,
            "mode": server_mode,
            "cfg": config_string,
            "iat": utc_now_iso(),
            "iss": "RemoteLink",
        }
        payload["sig"] = sign_payload(
            f"{rid}|{password}|{payload['iat']}", secret
        )
        encoded = b64url_encode(
            json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        )
        universal = f"remotelink://p/{encoded}"

        return LinkBundle(
            direct=direct,
            config=config_link,
            universal=universal,
            qr_data_uri=qr_data_uri(direct),
            qr_universal_data_uri=qr_data_uri(universal),
            payload=payload,
        )


def qr_data_uri(text: str, box_size: int = 8, border: int = 2) -> str:
    """Generate a QR code PNG as a data URI."""
    import qrcode
    from qrcode.image.styledpil import StyledPilImage

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    import base64
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")

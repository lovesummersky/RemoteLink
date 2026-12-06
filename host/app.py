"""RemoteLink web dashboard and API server."""
from __future__ import annotations

import argparse
import json
import webbrowser
from pathlib import Path
from typing import Any, Dict

from flask import Flask, jsonify, redirect, render_template, request, send_from_directory

from .config import Config
from .core import RemoteLinkCore
from .links import LinkBuilder
from .utils import b64url_decode, generate_password, resource_path

BASE_DIR = resource_path("host")
MOBILE_DIR = resource_path("mobile")


def create_app(config: Config | None = None) -> Flask:
    config = config or Config()
    core = RemoteLinkCore(config)
    builder = LinkBuilder(config)

    app = Flask(__name__, template_folder=str(BASE_DIR / "templates"),
                static_folder=str(BASE_DIR / "static"))
    app.config["JSON_AS_ASCII"] = False

    # ------------------------------------------------------------------ pages
    @app.route("/")
    def index():
        return render_template("index.html", version="1.0.0")

    @app.route("/decode")
    def decode_page():
        """Companion page that decodes a universal link (handy on the phone)."""
        return render_template("decode.html")

    @app.route("/app")
    def mobile_app_redirect():
        """Ensure trailing slash so relative asset paths resolve correctly."""
        return redirect("/app/")

    @app.route("/app/")
    def mobile_app():
        """Serve the installable mobile PWA (scan / paste / connect)."""
        return send_from_directory(str(MOBILE_DIR), "index.html")

    @app.route("/app/<path:filename>")
    def mobile_assets(filename):
        return send_from_directory(str(MOBILE_DIR), filename)

    # ------------------------------------------------------------------- APIs
    @app.route("/api/status")
    def api_status():
        return jsonify({"ok": True, "data": core.snapshot()})

    @app.route("/api/detect")
    def api_detect():
        """Detailed RustDesk detection trace for troubleshooting."""
        return jsonify({"ok": True, "data": core.detect_diagnostics()})

    @app.route("/api/link", methods=["POST"])
    def api_link():
        body = request.get_json(silent=True) or {}
        snapshot = core.snapshot()
        rid = body.get("id") or snapshot.get("id") or ""
        password = body.get("password") or config.get("rustdesk", "password", default="")
        if not rid:
            return jsonify({"ok": False, "error": "尚未获取到 RustDesk ID，请先启动 RustDesk"}), 400
        if not password:
            return jsonify({"ok": False, "error": "尚未设置密码，请先生成密钥"}), 400
        bundle = builder.build(rid, password, snapshot.get("tailnet_ip", ""))
        return jsonify({
            "ok": True,
            "data": {
                "direct": bundle.direct,
                "config": bundle.config,
                "universal": bundle.universal,
                "qr": bundle.qr_data_uri,                       # 默认：直连码（手机扫码唤起 RustDesk）
                "qr_universal": bundle.qr_universal_data_uri,   # 万能码（配套 RemoteLink App 专用）
                "payload": bundle.payload,
                "id": rid,
            },
        })

    @app.route("/api/password/rotate", methods=["POST"])
    def api_rotate_password():
        body = request.get_json(silent=True) or {}
        length = int(body.get("length") or config.get("security", "password_length", default=10))
        password = generate_password(max(6, min(32, length)))
        ok = core.set_password(password)
        if not ok:
            return jsonify({"ok": False, "error": "设置密码失败，请确认 RustDesk 已安装并以管理员权限运行本程序"}), 500
        return jsonify({"ok": True, "data": {"password": password}})

    @app.route("/api/tailscale/up", methods=["POST"])
    def api_tailscale_up():
        status = core.tailscale_up()
        return jsonify({"ok": status.ok, "data": status.to_dict()})

    @app.route("/api/tailscale/down", methods=["POST"])
    def api_tailscale_down():
        status = core.tailscale_down()
        return jsonify({"ok": True, "data": status.to_dict()})

    @app.route("/api/rustdesk/apply", methods=["POST"])
    def api_rustdesk_apply():
        ok = core.apply_server_config()
        return jsonify({"ok": ok, "data": {"applied": ok}})

    @app.route("/api/rustdesk/start", methods=["POST"])
    def api_rustdesk_start():
        ok = core.start_rustdesk()
        return jsonify({"ok": ok})

    @app.route("/api/config")
    def api_get_config():
        return jsonify({"ok": True, "data": config.public_dict()})

    @app.route("/api/config", methods=["POST"])
    def api_set_config():
        body = request.get_json(silent=True) or {}
        # Only allow known sections/keys to be updated.
        allowed = {
            ("tailscale", "auth_key"),
            ("tailscale", "enabled"),
            ("tailscale", "hostname_prefix"),
            ("tailscale", "accept_dns"),
            ("rustdesk", "exe_path"),
            ("rustdesk", "server_mode"),
            ("rustdesk", "id_server"),
            ("rustdesk", "relay_server"),
            ("rustdesk", "api_server"),
            ("rustdesk", "server_key"),
            ("security", "password_length"),
        }
        for section, values in body.items():
            if not isinstance(values, dict):
                continue
            for key, value in values.items():
                if (section, key) in allowed:
                    config.set(section, key, value=value)
        config.save()
        return jsonify({"ok": True, "data": config.public_dict()})

    @app.route("/api/decode", methods=["POST"])
    def api_decode():
        body = request.get_json(silent=True) or {}
        link = (body.get("link") or "").strip()
        if "://" not in link:
            return jsonify({"ok": False, "error": "链接格式不正确"}), 400
        try:
            encoded = link.split("://", 1)[1]
            if encoded.startswith("p/"):
                encoded = encoded[2:]
            payload = json.loads(b64url_decode(encoded).decode("utf-8"))
        except Exception as exc:
            return jsonify({"ok": False, "error": f"解析失败：{exc}"}), 400
        return jsonify({"ok": True, "data": payload})

    @app.route("/favicon.ico")
    def favicon():
        return send_from_directory(str(BASE_DIR / "static"), "favicon.svg",
                                   mimetype="image/svg+xml")

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="RemoteLink - 一键远程链接")
    parser.add_argument("--port", type=int, default=None, help="Web 服务端口")
    parser.add_argument("--host", default="0.0.0.0", help="监听地址")
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    args = parser.parse_args()

    config = Config()
    port = args.port or config.get("app", "port", default=8765)
    app = create_app(config)
    if not args.no_browser:
        try:
            webbrowser.open(f"http://127.0.0.1:{port}")
        except Exception:
            pass
    app.run(host=args.host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()

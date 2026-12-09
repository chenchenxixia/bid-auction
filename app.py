# -*- coding: utf-8 -*-
"""销售竞拍报价系统 — Flask 应用入口。

单进程运行：WebSocket 广播使用进程内连接表，请勿使用多 worker 启动。
"""
import os
import secrets
from flask import Flask, jsonify, send_from_directory
from werkzeug.exceptions import HTTPException

from db import init_db
from auth import auth_bp
from api_admin import admin_bp
from api_admin2 import admin2_bp
from api_customer import customer_bp

app = Flask(__name__, static_folder="static")

# 生产环境务必通过环境变量设置固定 SECRET_KEY；否则重启后会话失效。
_secret = os.environ.get("SECRET_KEY")
if not _secret:
    _secret = secrets.token_hex(32)
    print("[warn] 未设置 SECRET_KEY，已生成临时密钥；重启后所有登录会话将失效。")
app.secret_key = _secret

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "0") == "1",
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)

app.register_blueprint(auth_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(admin2_bp)
app.register_blueprint(customer_bp)

app.json.ensure_ascii = False


@app.after_request
def security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    return resp


@app.errorhandler(Exception)
def handle_error(e):
    """API 统一返回 JSON，避免前端拿到 HTML 500。"""
    if isinstance(e, HTTPException):
        return jsonify({"ok": False, "message": e.description}), e.code
    app.logger.exception("未处理的服务器异常")
    return jsonify({"ok": False, "message": "服务器内部错误"}), 500

# 竞拍实时 WebSocket（事件驱动广播）
from ws import register_sock as _register_sock
_register_sock(app)


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/health")
def health():
    return {"ok": True}


init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5091"))
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)

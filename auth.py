# -*- coding: utf-8 -*-
"""认证与通用辅助：登录/登出/当前用户/权限装饰器/操作日志。"""
import datetime
import os
import threading
import time
from functools import wraps
from flask import Blueprint, request, session, jsonify
from werkzeug.security import check_password_hash, generate_password_hash
from db import get_conn, now_str

auth_bp = Blueprint("auth", __name__)

# 登录失败限流：同一 IP + 账号 10 分钟内失败 5 次，锁定 5 分钟。
_LOGIN_FAILS = {}
_LOGIN_LOCK = threading.Lock()
_LOGIN_WINDOW = 600
_LOGIN_MAX_FAILS = 5
_LOGIN_LOCK_SECONDS = 300


def get_ip():
    """默认只信任 remote_addr；部署在可信反代后时设置 TRUST_PROXY=1。"""
    if os.environ.get("TRUST_PROXY", "0") == "1":
        xff = request.headers.get("X-Forwarded-For")
        if xff:
            return xff.split(",")[0].strip()
    return request.remote_addr or ""


def _login_key(username):
    return (get_ip(), username.strip().lower())


def _login_allowed(key):
    now = time.time()
    with _LOGIN_LOCK:
        rec = _LOGIN_FAILS.get(key)
        if not rec:
            return True, 0
        fails, first, locked_until = rec
        if locked_until and now < locked_until:
            return False, int(locked_until - now) + 1
        if now - first > _LOGIN_WINDOW:
            _LOGIN_FAILS.pop(key, None)
            return True, 0
        return True, 0


def _record_login_fail(key):
    now = time.time()
    with _LOGIN_LOCK:
        fails, first, _ = _LOGIN_FAILS.get(key, (0, now, 0))
        if now - first > _LOGIN_WINDOW:
            fails, first = 0, now
        fails += 1
        locked_until = now + _LOGIN_LOCK_SECONDS if fails >= _LOGIN_MAX_FAILS else 0
        _LOGIN_FAILS[key] = (fails, first, locked_until)


def _clear_login_fail(key):
    with _LOGIN_LOCK:
        _LOGIN_FAILS.pop(key, None)


def current_user():
    if session.get("utype"):
        return {
            "id": session.get("uid"),
            "type": session.get("utype"),
            "name": session.get("uname"),
            "role": session.get("urole"),
            "order_id": session.get("uorder"),
        }
    return None


def log_op(operator_type, operator_role, operator_name, action, target, detail=""):
    """写操作日志（独立连接，含时间与 IP；operator_id 用于本人识别）。"""
    u = current_user()
    operator_id = u.get("id") if u else None
    conn = get_conn()
    conn.execute(
        "INSERT INTO operation_logs(ts, ip, operator_type, operator_role, operator_name, operator_id, action, target, detail) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (now_str(), get_ip(), operator_type, operator_role, operator_name, operator_id,
         action, target, detail),
    )
    conn.commit()
    conn.close()


def _admin_valid(u):
    """校验管理员账号存在且启用（实时查库，删除/停用后立即失效）。"""
    conn = get_conn()
    row = conn.execute("SELECT status FROM users WHERE id=?", (u["id"],)).fetchone()
    conn.close()
    return bool(row and row["status"] == "active")


def _customer_valid(u):
    conn = get_conn()
    row = conn.execute("SELECT status FROM customers WHERE id=?", (u["id"],)).fetchone()
    conn.close()
    return bool(row and row["status"] == "active")


def admin_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        u = current_user()
        if not u or u["type"] != "admin":
            return jsonify({"ok": False, "message": "请先以管理员登录"}), 401
        if not _admin_valid(u):
            session.clear()
            return jsonify({"ok": False, "message": "账号已停用或不存在，请重新登录"}), 401
        return f(*a, **kw)
    return wrapper


def super_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        u = current_user()
        if not u or u["type"] != "admin":
            return jsonify({"ok": False, "message": "请先以管理员登录"}), 401
        if not _admin_valid(u):
            session.clear()
            return jsonify({"ok": False, "message": "账号已停用或不存在，请重新登录"}), 401
        if u["role"] != "super":
            return jsonify({"ok": False, "message": "仅总管理员可操作"}), 403
        return f(*a, **kw)
    return wrapper


def customer_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        u = current_user()
        if not u or u["type"] != "customer":
            return jsonify({"ok": False, "message": "请先以客户账号登录"}), 401
        if not _customer_valid(u):
            session.clear()
            return jsonify({"ok": False, "message": "临时账号已失效，请重新登录"}), 401
        return f(*a, **kw)
    return wrapper


@auth_bp.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    if not username or not password:
        return jsonify({"ok": False, "message": "请输入账号和密码"})

    key = _login_key(username)
    allowed, wait = _login_allowed(key)
    if not allowed:
        return jsonify({"ok": False, "message": "登录失败次数过多，请 %d 秒后再试" % wait}), 429

    conn = get_conn()
    # 1) 管理员
    row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if row:
        if not check_password_hash(row["password_hash"], password):
            conn.close()
            _record_login_fail(key)
            log_op("admin", row["role"], row["display_name"] or row["username"], "登录失败", "账号", "密码错误")
            return jsonify({"ok": False, "message": "账号或密码错误"})
        if row["status"] != "active":
            conn.close()
            return jsonify({"ok": False, "message": "该管理员账号已停用"})
        _clear_login_fail(key)
        session.clear()
        session["uid"] = row["id"]
        session["utype"] = "admin"
        session["uname"] = row["display_name"] or row["username"]
        session["urole"] = row["role"]
        conn.close()
        log_op("admin", row["role"], row["display_name"] or row["username"], "登录", "系统")
        return jsonify({"ok": True, "type": "admin", "name": row["display_name"] or row["username"],
                        "role": row["role"]})

    # 2) 客户（临时账号）
    row = conn.execute("SELECT * FROM customers WHERE username=?", (username,)).fetchone()
    if row:
        if not check_password_hash(row["password_hash"], password):
            conn.close()
            _record_login_fail(key)
            log_op("customer", None, row["cust_name"], "登录失败", "临时账号", "密码错误")
            return jsonify({"ok": False, "message": "账号或密码错误"})
        if row["status"] != "active":
            conn.close()
            return jsonify({"ok": False, "message": "临时账号已失效"})
        order = conn.execute("SELECT * FROM sales_orders WHERE id=?", (row["order_id"],)).fetchone()
        if order and order["status"] in ("disabled", "deleted"):
            conn.close()
            return jsonify({"ok": False, "message": "该报价单已停用或删除"})
        _clear_login_fail(key)
        session.clear()
        session["uid"] = row["id"]
        session["utype"] = "customer"
        session["uname"] = row["cust_name"]
        session["urole"] = None
        session["uorder"] = row["order_id"]
        conn.close()
        log_op("customer", None, row["cust_name"], "登录", "报价单#%s" % row["order_id"])
        return jsonify({"ok": True, "type": "customer", "name": row["cust_name"]})

    conn.close()
    _record_login_fail(key)
    return jsonify({"ok": False, "message": "账号或密码错误"})


@auth_bp.route("/api/change-password", methods=["POST"])
@admin_required
def change_password():
    data = request.get_json(silent=True) or {}
    old = data.get("old_password") or ""
    new = data.get("new_password") or ""
    if len(new) < 6:
        return jsonify({"ok": False, "message": "新密码至少 6 位"})
    u = current_user()
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "message": "账号不存在"}), 401
    if not check_password_hash(row["password_hash"], old):
        conn.close()
        return jsonify({"ok": False, "message": "原密码错误"})
    conn.execute("UPDATE users SET password_hash=? WHERE id=?",
                 (generate_password_hash(new), u["id"]))
    conn.commit()
    conn.close()
    log_op("admin", u["role"], u["name"], "修改密码", u["name"], "密码已修改")
    return jsonify({"ok": True, "message": "密码修改成功"})


@auth_bp.route("/api/logout", methods=["POST"])
def logout():
    u = current_user()
    if u:
        log_op(u["type"], u.get("role"), u["name"], "登出", "系统")
    session.clear()
    return jsonify({"ok": True})


@auth_bp.route("/api/me", methods=["GET"])
def me():
    u = current_user()
    if not u:
        return jsonify({"ok": False})
    return jsonify({"ok": True, "type": u["type"], "name": u["name"],
                    "role": u.get("role"), "order_id": u.get("order_id")})

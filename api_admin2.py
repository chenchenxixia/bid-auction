# -*- coding: utf-8 -*-
"""管理员 API：客商历史汇总 / 报表查询 / 操作日志 / 子管理员管理。"""
from flask import Blueprint, request, jsonify
from werkzeug.security import generate_password_hash
from db import get_conn, now_str
from auth import admin_required, super_required, current_user, log_op

admin2_bp = Blueprint("admin2", __name__)


@admin2_bp.route("/api/admin/customer-history", methods=["GET"])
@admin_required
def customer_history():
    u = current_user()
    cust_name = (request.args.get("cust_name") or "").strip()
    if not cust_name:
        return jsonify({"ok": False, "message": "请输入客商名称"})
    sql = (
        "SELECT o.id AS order_id, o.title, o.material_name, o.order_date, o.bid_end_time, "
        "o.status AS order_status, o.winner_bid_id, c.cust_name, c.username, c.status AS cust_status, "
        "b.id AS bid_id, b.price, b.remark, b.updated_at, b.submit_count "
        "FROM customers c JOIN sales_orders o ON c.order_id=o.id "
        "LEFT JOIN bids b ON b.customer_id=c.id "
        "WHERE c.cust_name LIKE ? AND o.status!='deleted'"
    )
    args = ["%" + cust_name + "%"]
    # 子管理员仅能查自己创建或被授权的报价单
    if u["role"] != "super":
        sql += " AND (o.created_by_id=? OR ','||IFNULL(o.authorized_ids,'')||',' LIKE ?)"
        args += [u["id"], "," + str(u["id"]) + ","]
    sql += " ORDER BY o.id DESC"
    conn = get_conn()
    rows = conn.execute(sql, args).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["is_winner"] = bool(r["winner_bid_id"] and r["bid_id"] == r["winner_bid_id"])
        result.append(d)
    return jsonify({"ok": True, "cust_name": cust_name, "rows": result})


@admin2_bp.route("/api/admin/report", methods=["GET"])
@admin_required
def report():
    u = current_user()
    oid = (request.args.get("oid") or "").strip()
    start = (request.args.get("start") or "").strip()
    end = (request.args.get("end") or "").strip()
    material = (request.args.get("material") or "").strip()
    cust = (request.args.get("cust") or "").strip()
    sql = ("SELECT o.title, o.material_name, o.spec, o.quantity, o.unit, o.order_date, "
           "o.bid_start_time, o.bid_end_time, o.status AS order_status, o.winner_bid_id, "
           "c.cust_name, b.id AS bid_id, b.price, b.remark, b.updated_at, b.submit_count "
           "FROM bids b JOIN sales_orders o ON b.order_id=o.id JOIN customers c ON b.customer_id=c.id "
           "WHERE 1=1")
    args = []
    # 子管理员仅见自己创建或被授权的报价单
    if u["role"] != "super":
        sql += " AND (o.created_by_id=? OR ','||IFNULL(o.authorized_ids,'')||',' LIKE ?)"
        args += [u["id"], "," + str(u["id"]) + ","]
    if oid:
        sql += " AND o.order_no LIKE ?"
        args.append("%" + oid + "%")
    if start:
        sql += " AND o.order_date >= ?"; args.append(start)
    if end:
        sql += " AND o.order_date <= ?"; args.append(end)
    if material:
        sql += " AND o.material_name LIKE ?"; args.append("%" + material + "%")
    if cust:
        sql += " AND c.cust_name LIKE ?"; args.append("%" + cust + "%")
    sql += " ORDER BY o.id DESC, b.price ASC"
    conn = get_conn()
    rows = conn.execute(sql, args).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["is_winner"] = bool(r["winner_bid_id"] and r["bid_id"] == r["winner_bid_id"])
        result.append(d)
    return jsonify({"ok": True, "rows": result})


@admin2_bp.route("/api/admin/logs", methods=["GET"])
@admin_required
def logs():
    u = current_user()
    start = (request.args.get("start") or "").strip()
    end = (request.args.get("end") or "").strip()
    operator = (request.args.get("operator") or "").strip()
    action = (request.args.get("action") or "").strip()

    sql = "SELECT ts, ip, operator_type, operator_role, operator_name, action, target, detail FROM operation_logs WHERE 1=1"
    args = []
    # 子管理员只能查看本人的操作记录；总管理员可查看所有人
    if u["role"] == "sub":
        sql += " AND operator_id = ?"
        args.append(u["id"])
    if start:
        sql += " AND ts >= ?"; args.append(start + " 00:00:00")
    if end:
        sql += " AND ts <= ?"; args.append(end + " 23:59:59")
    if operator:
        sql += " AND operator_name LIKE ?"; args.append("%" + operator + "%")
    if action:
        sql += " AND action LIKE ?"; args.append("%" + action + "%")
    sql += " ORDER BY id DESC LIMIT 500"
    conn = get_conn()
    rows = conn.execute(sql, args).fetchall()
    conn.close()
    return jsonify({"ok": True, "rows": [dict(r) for r in rows]})


@admin2_bp.route("/api/admin/subadmins/options", methods=["GET"])
@admin_required
def subadmin_options():
    """获取启用的子管理员列表（供授权选择，子管理员也可用）。"""
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, username, display_name FROM users WHERE role='sub' AND status='active' ORDER BY id"
    ).fetchall()
    conn.close()
    return jsonify({"ok": True, "rows": [dict(r) for r in rows]})


@admin2_bp.route("/api/admin/subadmins", methods=["GET"])
@super_required
def list_subadmins():
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, username, display_name, status, created_at FROM users WHERE role='sub' ORDER BY id"
    ).fetchall()
    conn.close()
    return jsonify({"ok": True, "rows": [dict(r) for r in rows]})


@admin2_bp.route("/api/admin/subadmins", methods=["POST"])
@super_required
def create_subadmin():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    display_name = (data.get("display_name") or username).strip()
    if not username or not password:
        return jsonify({"ok": False, "message": "请填写用户名和密码"})
    if len(password) < 6:
        return jsonify({"ok": False, "message": "密码至少 6 位"})
    conn = get_conn()
    if conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone():
        conn.close()
        return jsonify({"ok": False, "message": "该用户名已存在"})
    conn.execute(
        "INSERT INTO users(username, password_hash, role, display_name, status, created_at) "
        "VALUES(?,?,?,?, 'active', ?)",
        (username, generate_password_hash(password), "sub", display_name, now_str()),
    )
    conn.commit()
    conn.close()
    u = current_user()
    log_op("admin", u["role"], u["name"], "开通子管理员", username, display_name)
    return jsonify({"ok": True})


@admin2_bp.route("/api/admin/subadmins/<int:uid>/toggle", methods=["POST"])
@super_required
def toggle_subadmin(uid):
    data = request.get_json(silent=True) or {}
    new_status = data.get("status")
    if new_status not in ("active", "disabled"):
        return jsonify({"ok": False, "message": "无效状态"})
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE id=? AND role='sub'", (uid,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "message": "子管理员不存在"})
    conn.execute("UPDATE users SET status=? WHERE id=?", (new_status, uid))
    conn.commit()
    conn.close()
    u = current_user()
    log_op("admin", u["role"], u["name"],
           "停用子管理员" if new_status == "disabled" else "启用子管理员", row["username"], row["display_name"])
    return jsonify({"ok": True})


@admin2_bp.route("/api/admin/subadmins/<int:uid>", methods=["PUT"])
@super_required
def update_subadmin(uid):
    data = request.get_json(silent=True) or {}
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE id=? AND role='sub'", (uid,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "message": "子管理员不存在"})
    username = (data.get("username") or row["username"]).strip()
    display_name = (data.get("display_name") or row["display_name"] or username).strip()
    # 用户名唯一性（排除自身）
    dup = conn.execute("SELECT id FROM users WHERE username=? AND id!=?", (username, uid)).fetchone()
    if dup:
        conn.close()
        return jsonify({"ok": False, "message": "该用户名已存在"})
    conn.execute("UPDATE users SET username=?, display_name=? WHERE id=?",
                 (username, display_name, uid))
    password = data.get("password")
    if password:
        if len(password) < 6:
            conn.close()
            return jsonify({"ok": False, "message": "密码至少 6 位"})
        conn.execute("UPDATE users SET password_hash=? WHERE id=?",
                     (generate_password_hash(password), uid))
    conn.commit()
    conn.close()
    u = current_user()
    log_op("admin", u["role"], u["name"], "修改子管理员", username,
           display_name + ("；重置密码" if password else ""))
    return jsonify({"ok": True})


@admin2_bp.route("/api/admin/subadmins/<int:uid>", methods=["DELETE"])
@super_required
def delete_subadmin(uid):
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE id=? AND role='sub'", (uid,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "message": "子管理员不存在"})
    conn.execute("DELETE FROM users WHERE id=?", (uid,))
    conn.commit()
    conn.close()
    u = current_user()
    log_op("admin", u["role"], u["name"], "删除子管理员", row["username"], row["display_name"])
    return jsonify({"ok": True})


@admin2_bp.route("/api/admin/orders/<int:oid>/logs", methods=["GET"])
@admin_required
def order_logs(oid):
    """报价单修改记录：该单全部相关操作日志（仅子管理员/总管理员可见）。"""
    from api_admin import _can_view
    u = current_user()
    conn = get_conn()
    o = conn.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    if not o or o["status"] == "deleted":
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404
    if not _can_view(u, o):
        conn.close()
        return jsonify({"ok": False, "message": "无权查看该报价单"}), 403
    rows = conn.execute(
        "SELECT ts, ip, operator_type, operator_role, operator_name, action, target, detail "
        "FROM operation_logs WHERE target = ? ORDER BY id DESC LIMIT 200",
        ("报价单#" + str(oid),),
    ).fetchall()
    conn.close()
    return jsonify({"ok": True, "rows": [dict(r) for r in rows]})


@admin2_bp.route("/api/admin/orders/<int:oid>/bid-events", methods=["GET"])
@admin_required
def order_bid_events(oid):
    """报价/加价流水（完整时间线，用于事后审计）。"""
    from api_admin import _can_view
    u = current_user()
    conn = get_conn()
    o = conn.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    if not o or o["status"] == "deleted":
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404
    if not _can_view(u, o):
        conn.close()
        return jsonify({"ok": False, "message": "无权查看该报价单"}), 403
    rows = conn.execute(
        "SELECT e.id, e.price, e.delta, e.remark, e.created_at, c.cust_name "
        "FROM bid_events e JOIN customers c ON e.customer_id=c.id "
        "WHERE e.order_id=? ORDER BY e.id DESC LIMIT 1000",
        (oid,),
    ).fetchall()
    conn.close()
    return jsonify({"ok": True, "rows": [dict(r) for r in rows]})

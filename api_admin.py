# -*- coding: utf-8 -*-
"""管理员 API：报价单管理（新建/列表/详情/修改/删除/停用启用/标记中标/授权）。"""
import datetime
import math
from flask import Blueprint, request, jsonify
from db import get_conn, now_str
from logic import (gen_temp_account, refresh_order_status, refresh_all_orders,
                   gen_order_no, gen_client_no, now_ms, parse_dt)
from auth import admin_required, super_required, current_user, log_op

admin_bp = Blueprint("admin", __name__)


def _can_view(u, o):
    """总管理员可看全部；子管理员可看自己创建的或被授权的。"""
    if u["role"] == "super":
        return True
    if o["created_by_id"] == u["id"]:
        return True
    auth_ids = [x for x in (o["authorized_ids"] or "").split(",") if x]
    return str(u["id"]) in auth_ids


def _can_manage(u, o):
    """管理（修改/删除/停用/中标/授权）仅创建者或总管理员。"""
    if u["role"] == "super":
        return True
    return o["created_by_id"] == u["id"]


def _make_title(order_date, material_name):
    try:
        d = datetime.datetime.strptime(order_date, "%Y-%m-%d")
        return "%d年%d月%d日%s" % (d.year, d.month, d.day, material_name)
    except (ValueError, TypeError):
        return "%s" % material_name


@admin_bp.route("/api/admin/orders", methods=["GET"])
@admin_required
def list_orders():
    u = current_user()
    q = (request.args.get("q") or "").strip()
    date = (request.args.get("date") or "").strip()
    conn = get_conn()
    # 一次批量刷新所有到期单，避免循环里逐单查询/提交
    refresh_all_orders(conn)
    sql = (
        "SELECT o.*, "
        "(SELECT COUNT(*) FROM customers c WHERE c.order_id=o.id) AS cust_cnt, "
        "(SELECT COUNT(*) FROM bids b WHERE b.order_id=o.id) AS bid_cnt "
        "FROM sales_orders o WHERE o.status!='deleted'"
    )
    args = []
    if u["role"] != "super":
        sql += " AND (o.created_by_id=? OR ','||IFNULL(o.authorized_ids,'')||',' LIKE ?)"
        args += [u["id"], "," + str(u["id"]) + ","]
    if q:
        sql += " AND (o.order_no LIKE ? OR o.material_name LIKE ? OR o.title LIKE ?)"
        args += ["%" + q + "%"] * 3
    if date:
        sql += " AND o.order_date = ?"
        args.append(date)
    sql += " ORDER BY o.id DESC"
    orders = conn.execute(sql, args).fetchall()
    conn.close()
    result = [{
        "id": o["id"], "order_no": o["order_no"], "title": o["title"],
        "material_name": o["material_name"], "order_date": o["order_date"],
        "bid_start_time": o["bid_start_time"], "bid_end_time": o["bid_end_time"],
        "status": o["status"], "cust_cnt": o["cust_cnt"], "bid_cnt": o["bid_cnt"],
        "created_at": o["created_at"], "mode": o["mode"] or "one_price",
        "start_price": o["start_price"],
    } for o in orders]
    return jsonify({"ok": True, "orders": result})


@admin_bp.route("/api/admin/orders", methods=["POST"])
@admin_required
def create_order():
    data = request.get_json(silent=True) or {}
    material_name = (data.get("material_name") or "").strip()
    if not material_name:
        return jsonify({"ok": False, "message": "请填写物料名称"})
    bid_start = data.get("bid_start_time") or ""
    bid_end = data.get("bid_end_time") or ""
    if not bid_start or not bid_end:
        return jsonify({"ok": False, "message": "请设置报价开始与截止时间"})
    st, en = parse_dt(bid_start), parse_dt(bid_end)
    if not st or not en:
        return jsonify({"ok": False, "message": "报价时间格式不正确"})
    if en <= st:
        return jsonify({"ok": False, "message": "截止时间必须晚于开始时间"})
    mode = data.get("mode") or "one_price"
    if mode not in ("one_price", "auction"):
        mode = "one_price"
    start_price = None
    if mode == "auction":
        try:
            start_price = float(data.get("start_price") or 0)
        except (TypeError, ValueError):
            return jsonify({"ok": False, "message": "竞拍模式请填写有效的起拍价"})
        if not math.isfinite(start_price) or start_price <= 0:
            return jsonify({"ok": False, "message": "起拍价必须为大于 0 的有效数字"})
    customers = data.get("customers") or []
    if not customers:
        return jsonify({"ok": False, "message": "请至少选择一家参与报价的客户"})

    order_date = (data.get("order_date") or datetime.date.today().strftime("%Y-%m-%d"))
    title = _make_title(order_date, material_name)
    spec = (data.get("spec") or "").strip()
    quantity = (data.get("quantity") or "").strip()
    unit = (data.get("unit") or "").strip()
    remark = (data.get("remark") or "").strip()

    u = current_user()
    conn = get_conn()
    # 解析客户：优先从客户主数据（启用状态）按 client_id 取名称，否则用提交的名称
    names = []
    for c in customers:
        cid = c.get("client_id")
        nm = str(c.get("cust_name", "")).strip()
        if cid:
            cl = conn.execute(
                "SELECT * FROM clients WHERE id=? AND status='active'", (cid,)
            ).fetchone()
            if cl:
                nm = cl["client_name"]
        if nm:
            names.append((nm, cid))
    if not names:
        conn.close()
        return jsonify({"ok": False, "message": "请至少选择一家参与报价的客户"})
    try:
        # 串行化“取号 + 插入”，避免并发建单撞 order_no
        conn.execute("BEGIN IMMEDIATE")
        order_no = gen_order_no(conn)
        cur = conn.execute(
            "INSERT INTO sales_orders(order_no, title, material_name, spec, quantity, unit, order_date, remark, "
            "bid_start_time, bid_end_time, mode, start_price, status, winner_bid_id, created_by, created_by_id, created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'active',NULL,?,?,?)",
            (order_no, title, material_name, spec, quantity, unit, order_date, remark,
             bid_start.replace("T", " "), bid_end.replace("T", " "), mode, start_price,
             u["name"], u["id"], now_str()),
        )
        order_id = cur.lastrowid
        accounts = []
        for nm, cid in names:
            uname, pwd = gen_temp_account(conn, order_id, nm, client_id=cid)
            accounts.append({"cust_name": nm, "username": uname, "password": pwd})
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    log_op("admin", u.get("role"), u["name"], "新建报价单", "报价单#%s" % order_id,
           "%s 客户%s家" % (title, len(names)))
    return jsonify({"ok": True, "order_id": order_id, "order_no": order_no, "title": title,
                    "accounts": accounts})


@admin_bp.route("/api/admin/orders/<int:oid>", methods=["GET"])
@admin_required
def get_order(oid):
    u = current_user()
    conn = get_conn()
    o = refresh_order_status(conn, oid)
    if not o or o["status"] == "deleted":
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404
    if not _can_view(u, o):
        conn.close()
        return jsonify({"ok": False, "message": "无权查看该报价单（未获创建者授权）"}), 403
    can_manage = _can_manage(u, o)
    customers = conn.execute(
        "SELECT id, cust_name, username, password_plain, status FROM customers WHERE order_id=? ORDER BY id",
        (oid,),
    ).fetchall()
    bids = conn.execute(
        "SELECT b.id, b.price, b.remark, b.created_at, b.updated_at, b.submit_count, "
        "c.cust_name, c.id AS customer_id FROM bids b JOIN customers c ON b.customer_id=c.id "
        "WHERE b.order_id=? ORDER BY b.price ASC, b.updated_at ASC",
        (oid,),
    ).fetchall()
    top = conn.execute(
        "SELECT MAX(price) p FROM bids WHERE order_id=?", (oid,)
    ).fetchone()["p"]
    conn.close()

    bid_list = [dict(b) for b in bids]
    min_id = bid_list[0]["id"] if bid_list else None
    max_id = bid_list[-1]["id"] if bid_list else None
    current_top = top if top is not None else o["start_price"]
    customer_list = []
    for c in customers:
        d = dict(c)
        # 只读被授权的子管理员不应拿到临时账号明文密码
        if not can_manage:
            d["password_plain"] = None
        customer_list.append(d)
    return jsonify({
        "ok": True,
        "order": dict(o),
        "customers": customer_list,
        "bids": bid_list,
        "min_bid_id": min_id,
        "max_bid_id": max_id,
        "winner_bid_id": o["winner_bid_id"],
        "can_manage": can_manage,
        "current_top_price": current_top,
        "server_time": now_ms(),
    })


@admin_bp.route("/api/admin/orders/<int:oid>", methods=["PUT"])
@admin_required
def update_order(oid):
    u = current_user()
    data = request.get_json(silent=True) or {}
    conn = get_conn()
    o = conn.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    if not o or o["status"] == "deleted":
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404
    if not _can_manage(u, o):
        conn.close()
        return jsonify({"ok": False, "message": "无权管理该报价单（仅创建者或总管理员）"}), 403

    material_name = (data.get("material_name") or o["material_name"]).strip()
    order_date = (data.get("order_date") or o["order_date"])
    title = _make_title(order_date, material_name)

    # 竞拍方式与起拍价（有出价后禁止切换方式）
    mode = data.get("mode") or o["mode"]
    if mode not in ("one_price", "auction"):
        mode = o["mode"]
    bid_cnt = conn.execute(
        "SELECT COUNT(*) c FROM bids WHERE order_id=?", (oid,)
    ).fetchone()["c"]
    if bid_cnt and mode != o["mode"]:
        conn.close()
        return jsonify({"ok": False, "message": "已有客户出价，不能修改竞拍方式"})
    if mode == "auction":
        try:
            sp = float(data.get("start_price") if data.get("start_price") not in (None, "") else o["start_price"] or 0)
        except (TypeError, ValueError):
            conn.close()
            return jsonify({"ok": False, "message": "竞拍模式请填写有效的起拍价"})
        if not math.isfinite(sp) or sp <= 0:
            conn.close()
            return jsonify({"ok": False, "message": "起拍价必须为大于 0 的有效数字"})
        start_price = sp
    else:
        start_price = None

    conn.execute(
        "UPDATE sales_orders SET title=?, material_name=?, spec=?, quantity=?, unit=?, order_date=?, "
        "remark=?, bid_start_time=?, bid_end_time=?, mode=?, start_price=? WHERE id=?",
        (title, material_name, (data.get("spec") or "").strip(), (data.get("quantity") or "").strip(),
         (data.get("unit") or "").strip(), order_date, (data.get("remark") or "").strip(),
         (data.get("bid_start_time") or o["bid_start_time"]).replace("T", " "),
         (data.get("bid_end_time") or o["bid_end_time"]).replace("T", " "),
         mode, start_price, oid),
    )
    conn.commit()
    conn.close()
    u = current_user()
    log_op("admin", u.get("role"), u["name"], "修改报价单", "报价单#%s" % oid, title)
    return jsonify({"ok": True, "title": title})


@admin_bp.route("/api/admin/orders/<int:oid>", methods=["DELETE"])
@admin_required
def delete_order(oid):
    u = current_user()
    conn = get_conn()
    o = conn.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    if not o or o["status"] == "deleted":
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404
    if not _can_manage(u, o):
        conn.close()
        return jsonify({"ok": False, "message": "无权管理该报价单（仅创建者或总管理员）"}), 403
    conn.execute("UPDATE sales_orders SET status='deleted', deleted_at=? WHERE id=?", (now_str(), oid))
    conn.execute("UPDATE customers SET status='disabled' WHERE order_id=?", (oid,))
    conn.commit()
    conn.close()
    u = current_user()
    log_op("admin", u.get("role"), u["name"], "删除报价单", "报价单#%s" % oid, o["title"])
    return jsonify({"ok": True})


@admin_bp.route("/api/admin/orders/<int:oid>/status", methods=["POST"])
@admin_required
def toggle_order_status(oid):
    u = current_user()
    data = request.get_json(silent=True) or {}
    new_status = data.get("status")
    if new_status not in ("active", "disabled"):
        return jsonify({"ok": False, "message": "无效状态"})
    conn = get_conn()
    o = conn.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    if not o or o["status"] == "deleted":
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404
    if not _can_manage(u, o):
        conn.close()
        return jsonify({"ok": False, "message": "无权管理该报价单（仅创建者或总管理员）"}), 403

    if new_status == "disabled":
        conn.execute("UPDATE sales_orders SET status='disabled' WHERE id=?", (oid,))
        # 只标记因整单停用而禁用的账号，不影响管理员单独停用的账号
        conn.execute(
            "UPDATE customers SET status='disabled', disabled_by_order=1 "
            "WHERE order_id=? AND status='active'", (oid,))
    else:  # 启用
        o = refresh_order_status(conn, oid)
        if o and o["status"] == "finished":
            conn.close()
            return jsonify({"ok": False, "message": "该报价单已结束，无法启用"})
        conn.execute("UPDATE sales_orders SET status='active' WHERE id=?", (oid,))
        conn.execute(
            "UPDATE customers SET status='active', disabled_by_order=0 "
            "WHERE order_id=? AND disabled_by_order=1", (oid,))
    conn.commit()
    conn.close()
    u = current_user()
    log_op("admin", u.get("role"), u["name"],
           "停用报价单" if new_status == "disabled" else "启用报价单", "报价单#%s" % oid, o["title"])
    return jsonify({"ok": True})


@admin_bp.route("/api/admin/orders/<int:oid>/winner", methods=["POST"])
@admin_required
def mark_winner(oid):
    u = current_user()
    data = request.get_json(silent=True) or {}
    bid_id = data.get("bid_id")
    conn = get_conn()
    o = conn.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    if not o or o["status"] == "deleted":
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404
    if not _can_manage(u, o):
        conn.close()
        return jsonify({"ok": False, "message": "无权管理该报价单（仅创建者或总管理员）"}), 403
    if o["mode"] == "auction":
        conn.close()
        return jsonify({"ok": False, "message": "竞拍单按结束时最高价自动中标，不支持手动设置"})
    if bid_id is None:
        bid_id = None  # 清除中标
    else:
        b = conn.execute("SELECT id, price FROM bids WHERE id=? AND order_id=?", (bid_id, oid)).fetchone()
        if not b:
            conn.close()
            return jsonify({"ok": False, "message": "报价不存在"})
    conn.execute("UPDATE sales_orders SET winner_bid_id=? WHERE id=?", (bid_id, oid))
    conn.commit()
    conn.close()
    u = current_user()
    log_op("admin", u.get("role"), u["name"], "标记中标" if bid_id else "取消中标",
           "报价单#%s" % oid, "bid#%s" % bid_id if bid_id else "")
    return jsonify({"ok": True})


@admin_bp.route("/api/admin/orders/<int:oid>/authorize", methods=["POST"])
@admin_required
def authorize_order(oid):
    u = current_user()
    data = request.get_json(silent=True) or {}
    sub_ids = [str(x) for x in (data.get("sub_ids") or [])]
    conn = get_conn()
    o = conn.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    if not o or o["status"] == "deleted":
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404
    if not _can_manage(u, o):
        conn.close()
        return jsonify({"ok": False, "message": "无权管理该报价单（仅创建者或总管理员）"}), 403
    uniq = list(dict.fromkeys(sub_ids))
    if uniq:
        ph = ",".join("?" * len(uniq))
        cnt = conn.execute(
            "SELECT COUNT(*) c FROM users WHERE role='sub' AND id IN (%s)" % ph, uniq
        ).fetchone()["c"]
        if cnt != len(uniq):
            conn.close()
            return jsonify({"ok": False, "message": "包含无效的子管理员"})
    conn.execute("UPDATE sales_orders SET authorized_ids=? WHERE id=?", (",".join(uniq), oid))
    conn.commit()
    conn.close()
    log_op("admin", u["role"], u["name"], "授权报价单", "报价单#%s" % oid,
           "授权子管理员: " + (",".join(uniq) or "无"))
    return jsonify({"ok": True})


@admin_bp.route("/api/admin/orders/<int:oid>/owner", methods=["POST"])
@super_required
def change_owner(oid):
    """总管理员修改报价单归属者（owner_id 为空则归属总管理员）。"""
    u = current_user()
    data = request.get_json(silent=True) or {}
    owner_id = data.get("owner_id")
    conn = get_conn()
    o = conn.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    if not o or o["status"] == "deleted":
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404
    if owner_id:
        row = conn.execute(
            "SELECT * FROM users WHERE id=? AND role='sub'", (owner_id,)
        ).fetchone()
        if not row:
            conn.close()
            return jsonify({"ok": False, "message": "无效的子管理员"})
        new_name = row["display_name"] or row["username"]
    else:
        owner_id = None
        new_name = "总管理员"
    conn.execute("UPDATE sales_orders SET created_by_id=?, created_by=? WHERE id=?",
                 (owner_id, new_name, oid))
    conn.commit()
    conn.close()
    log_op("admin", u["role"], u["name"], "修改归属者", "报价单#%s" % oid,
           "归属 -> %s" % new_name)
    return jsonify({"ok": True, "owner": new_name})


@admin_bp.route("/api/admin/orders/<int:oid>/customer/<int:cid>/status", methods=["POST"])
@admin_required
def toggle_customer_status(oid, cid):
    """停用/启用报价单的临时账号（仅创建者/总管理员）。"""
    u = current_user()
    data = request.get_json(silent=True) or {}
    new_status = data.get("status")
    if new_status not in ("active", "disabled"):
        return jsonify({"ok": False, "message": "无效状态"})
    conn = get_conn()
    o = conn.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    if not o or o["status"] == "deleted":
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404
    if not _can_manage(u, o):
        conn.close()
        return jsonify({"ok": False, "message": "无权管理该报价单（仅创建者或总管理员）"}), 403
    cust = conn.execute("SELECT * FROM customers WHERE id=? AND order_id=?", (cid, oid)).fetchone()
    if not cust:
        conn.close()
        return jsonify({"ok": False, "message": "临时账号不存在"}), 404
    # 手工启停视为管理员明确操作，清除“整单停用”标记
    conn.execute("UPDATE customers SET status=?, disabled_by_order=0 WHERE id=?", (new_status, cid))
    conn.commit()
    conn.close()
    log_op("admin", u["role"], u["name"],
           "启用临时账号" if new_status == "active" else "停用临时账号",
           "报价单#%s" % oid, "%s(%s)" % (cust["cust_name"], cust["username"]))
    return jsonify({"ok": True})


# ---------------- 客户主数据（编号/名称/备注 + 启停删） ----------------

@admin_bp.route("/api/admin/clients", methods=["GET"])
@admin_required
def list_clients():
    u = current_user()
    status = request.args.get("status", "")
    conn = get_conn()
    if status in ("active", "disabled"):
        rows = conn.execute(
            "SELECT * FROM clients WHERE status=? ORDER BY id DESC", (status,)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM clients ORDER BY id DESC").fetchall()
    conn.close()
    return jsonify({"ok": True, "clients": [dict(r) for r in rows]})


@admin_bp.route("/api/admin/clients", methods=["POST"])
@admin_required
def add_client():
    u = current_user()
    data = request.get_json(silent=True) or {}
    client_name = (data.get("client_name") or "").strip()
    remark = (data.get("remark") or "").strip()
    if not client_name:
        return jsonify({"ok": False, "message": "请填写客户名称"})
    conn = get_conn()
    client_no = gen_client_no(conn)  # 编号自动生成（KH+4位流水，唯一）
    cur = conn.execute(
        "INSERT INTO clients(client_no, client_name, remark, status, created_at) VALUES(?,?,?,'active',?)",
        (client_no, client_name, remark, now_str()),
    )
    conn.commit()
    conn.close()
    log_op("admin", u["role"], u["name"], "新增客户", "客户#%s" % client_no, client_name)
    return jsonify({"ok": True, "id": cur.lastrowid, "client_no": client_no})


@admin_bp.route("/api/admin/clients/<int:cid>", methods=["PUT"])
@admin_required
def update_client(cid):
    u = current_user()
    data = request.get_json(silent=True) or {}
    client_name = (data.get("client_name") or "").strip()
    remark = (data.get("remark") or "").strip()
    if not client_name:
        return jsonify({"ok": False, "message": "请填写客户名称"})
    conn = get_conn()
    cl = conn.execute("SELECT * FROM clients WHERE id=?", (cid,)).fetchone()
    if not cl:
        conn.close()
        return jsonify({"ok": False, "message": "客户不存在"}), 404
    conn.execute("UPDATE clients SET client_name=?, remark=? WHERE id=?",
                 (client_name, remark, cid))
    conn.commit()
    conn.close()
    log_op("admin", u["role"], u["name"], "修改客户", "客户#%s" % cl["client_no"], client_name)
    return jsonify({"ok": True})


@admin_bp.route("/api/admin/clients/<int:cid>/status", methods=["POST"])
@admin_required
def toggle_client_status(cid):
    u = current_user()
    data = request.get_json(silent=True) or {}
    new_status = data.get("status")
    if new_status not in ("active", "disabled"):
        return jsonify({"ok": False, "message": "无效状态"})
    conn = get_conn()
    cl = conn.execute("SELECT * FROM clients WHERE id=?", (cid,)).fetchone()
    if not cl:
        conn.close()
        return jsonify({"ok": False, "message": "客户不存在"}), 404
    conn.execute("UPDATE clients SET status=? WHERE id=?", (new_status, cid))
    conn.commit()
    conn.close()
    log_op("admin", u["role"], u["name"],
           "启用客户" if new_status == "active" else "停用客户",
           "客户#%s" % cl["client_no"], cl["client_name"])
    return jsonify({"ok": True})


@admin_bp.route("/api/admin/clients/<int:cid>", methods=["DELETE"])
@admin_required
def delete_client(cid):
    u = current_user()
    conn = get_conn()
    cl = conn.execute("SELECT * FROM clients WHERE id=?", (cid,)).fetchone()
    if not cl:
        conn.close()
        return jsonify({"ok": False, "message": "客户不存在"}), 404
    conn.execute("DELETE FROM clients WHERE id=?", (cid,))
    conn.commit()
    conn.close()
    log_op("admin", u["role"], u["name"], "删除客户", "客户#%s" % cl["client_no"], cl["client_name"])
    return jsonify({"ok": True})

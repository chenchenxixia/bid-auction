# -*- coding: utf-8 -*-
"""客户 API：查看本报价单（含自己报价）、提交/修改报价。"""
import datetime
import math
from flask import Blueprint, request, jsonify, session
from db import get_conn, now_str
from logic import parse_dt, refresh_order_status, now_ms
from auth import customer_required, log_op
from ws import broadcast_order, broadcast_admin

customer_bp = Blueprint("customer", __name__)


def _cust_context(conn):
    c = conn.execute("SELECT * FROM customers WHERE id=?", (session["uid"],)).fetchone()
    if not c:
        return None, None
    o = refresh_order_status(conn, c["order_id"])
    return c, o


@customer_bp.route("/api/order", methods=["GET"])
@customer_required
def get_order():
    conn = get_conn()
    c, o = _cust_context(conn)
    if not c or not o:
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404
    mybid = conn.execute(
        "SELECT price, remark, updated_at, submit_count, created_at FROM bids WHERE customer_id=?",
        (c["id"],),
    ).fetchone()
    top = conn.execute(
        "SELECT MAX(price) p FROM bids WHERE order_id=?", (o["id"],)
    ).fetchone()["p"]
    current_top = top if top is not None else o["start_price"]
    conn.close()

    message = None
    if o["status"] in ("disabled", "deleted"):
        message = "该报价单已停用或删除，无法报价"
    elif c["status"] != "active":
        message = "您的临时账号已失效，无法报价"
    elif o["status"] == "finished":
        message = "本次报价已结束"

    return jsonify({
        "ok": True,
        "order": {
            "id": o["id"], "title": o["title"], "material_name": o["material_name"],
            "spec": o["spec"], "quantity": o["quantity"], "unit": o["unit"],
            "order_date": o["order_date"], "remark": o["remark"],
            "bid_start_time": o["bid_start_time"], "bid_end_time": o["bid_end_time"],
            "status": o["status"], "mode": o["mode"] or "one_price",
            "start_price": o["start_price"], "current_top_price": current_top,
        },
        "customer": {"cust_name": c["cust_name"], "username": c["username"], "status": c["status"]},
        "mybid": dict(mybid) if mybid else None,
        "message": message,
        "server_time": now_ms(),
    })


@customer_bp.route("/api/order/bid", methods=["POST"])
@customer_required
def submit_bid():
    data = request.get_json(silent=True) or {}
    try:
        price = float(data.get("price"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "message": "请输入有效的报价单价"})
    if not math.isfinite(price) or price <= 0:
        return jsonify({"ok": False, "message": "报价必须为大于 0 的有效数字"})
    remark = (data.get("remark") or "").strip()

    conn = get_conn()
    c, o = _cust_context(conn)
    if not c or not o:
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404

    # 状态校验（按服务器时间）
    if o["status"] in ("disabled", "deleted"):
        conn.close()
        log_op("customer", None, c["cust_name"], "报价被拒", "报价单#%s" % o["id"], "该报价单已停用或删除")
        return jsonify({"ok": False, "message": "该报价单已停用或删除，无法报价"})
    if o["mode"] == "auction":
        conn.close()
        return jsonify({"ok": False, "message": "该报价单为竞拍模式，请使用 +5 / +10 加价按钮出价"})
    if c["status"] != "active":
        conn.close()
        return jsonify({"ok": False, "message": "您的临时账号已失效，无法报价"})
    if o["status"] != "active":
        conn.close()
        return jsonify({"ok": False, "message": "本次报价已结束，无法提交"})
    now = datetime.datetime.now()
    st = parse_dt(o["bid_start_time"])
    en = parse_dt(o["bid_end_time"])
    if st and now < st:
        conn.close()
        return jsonify({"ok": False, "message": "尚未到报价开始时间"})
    if en and now > en:
        conn.close()
        return jsonify({"ok": False, "message": "已超过报价截止时间，无法提交"})

    exist = conn.execute(
        "SELECT id, submit_count FROM bids WHERE order_id=? AND customer_id=?",
        (o["id"], c["id"]),
    ).fetchone()
    if exist:
        conn.execute(
            "UPDATE bids SET price=?, remark=?, updated_at=?, submit_count=submit_count+1 WHERE id=?",
            (price, remark, now_str(), exist["id"]),
        )
        action = "修改报价"
    else:
        conn.execute(
            "INSERT INTO bids(order_id, customer_id, price, remark, created_at, updated_at, submit_count) "
            "VALUES(?,?,?,?,?,?,1)",
            (o["id"], c["id"], price, remark, now_str(), now_str()),
        )
        action = "提交报价"
    conn.execute(
        "INSERT INTO bid_events(order_id, customer_id, price, delta, remark, created_at) "
        "VALUES(?,?,?,?,?,?)",
        (o["id"], c["id"], price, None, remark, now_str()),
    )
    conn.commit()
    conn.close()
    log_op("customer", None, c["cust_name"], action, "报价单#%s" % o["id"], "报价 %.2f" % price)
    return jsonify({"ok": True, "message": "报价已提交"})


@customer_bp.route("/api/order/auction-bid", methods=["POST"])
@customer_required
def auction_bid():
    """竞拍加价：在当前最高价基础上 +1 / +3 / +5 / +10 元。"""
    data = request.get_json(silent=True) or {}
    delta = data.get("delta")
    try:
        delta = float(delta)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "message": "加价幅度必须为 1、3、5 或 10 元"})
    if delta not in (1, 3, 5, 10):
        return jsonify({"ok": False, "message": "加价幅度必须为 1、3、5 或 10 元"})

    conn = get_conn()
    c, o = _cust_context(conn)
    if not c or not o:
        conn.close()
        return jsonify({"ok": False, "message": "报价单不存在"}), 404

    if o["status"] in ("disabled", "deleted"):
        conn.close()
        return jsonify({"ok": False, "message": "该报价单已停用或删除，无法出价"})
    if c["status"] != "active":
        conn.close()
        return jsonify({"ok": False, "message": "您的临时账号已失效，无法出价"})
    if o["mode"] != "auction":
        conn.close()
        return jsonify({"ok": False, "message": "该报价单为一口价模式，请直接输入报价"})
    if o["status"] != "active":
        conn.close()
        return jsonify({"ok": False, "message": "本次竞拍已结束，无法出价"})
    now = datetime.datetime.now()
    st = parse_dt(o["bid_start_time"])
    en = parse_dt(o["bid_end_time"])
    if st and now < st:
        conn.close()
        return jsonify({"ok": False, "message": "尚未到竞拍开始时间"})
    if en and now > en:
        conn.close()
        return jsonify({"ok": False, "message": "已超过竞拍截止时间，无法出价"})

    # 加锁读取当前最高价，避免并发加价读到同一价格而并列。
    conn.execute("BEGIN IMMEDIATE")
    top = conn.execute(
        "SELECT MAX(price) p FROM bids WHERE order_id=?", (o["id"],)
    ).fetchone()["p"]
    cur_top = top if top is not None else (o["start_price"] or 0)
    new_price = cur_top + delta

    exist = conn.execute(
        "SELECT id, submit_count FROM bids WHERE order_id=? AND customer_id=?",
        (o["id"], c["id"]),
    ).fetchone()
    if exist:
        conn.execute(
            "UPDATE bids SET price=?, updated_at=?, submit_count=submit_count+1 WHERE id=?",
            (new_price, now_str(), exist["id"]),
        )
    else:
        conn.execute(
            "INSERT INTO bids(order_id, customer_id, price, remark, created_at, updated_at, submit_count) "
            "VALUES(?,?,?,NULL,?,?,1)",
            (o["id"], c["id"], new_price, now_str(), now_str()),
        )
    conn.execute(
        "INSERT INTO bid_events(order_id, customer_id, price, delta, remark, created_at) "
        "VALUES(?,?,?,?,NULL,?)",
        (o["id"], c["id"], new_price, delta, now_str()),
    )
    conn.commit()
    conn.close()
    log_op("customer", None, c["cust_name"], "竞拍加价", "报价单#%s" % o["id"],
           "+%.0f 元 -> %.2f" % (delta, new_price))
    # 事件驱动：立即广播给该订单所有在线客户/管理员（WebSocket，零轮询）
    broadcast_order(o["id"], {"top": new_price})
    # 管理员广播完整报价快照（含最高/最低/中标），前端实时重绘报价表
    conn2 = get_conn()
    rows = conn2.execute(
        "SELECT b.id, b.price, b.remark, b.created_at, b.updated_at, b.submit_count, "
        "c.cust_name, c.id AS customer_id FROM bids b JOIN customers c ON b.customer_id=c.id "
        "WHERE b.order_id=? ORDER BY b.price ASC, b.updated_at ASC", (o["id"],)
    ).fetchall()
    oo = conn2.execute("SELECT winner_bid_id FROM sales_orders WHERE id=?", (o["id"],)).fetchone()
    conn2.close()
    bl = [dict(x) for x in rows]
    broadcast_admin(o["id"], {
        "top": new_price,
        "bids": bl,
        "min_bid_id": bl[0]["id"] if bl else None,
        "max_bid_id": bl[-1]["id"] if bl else None,
        "winner_bid_id": oo["winner_bid_id"] if oo else None,
    })
    return jsonify({"ok": True, "current_top_price": new_price, "message": "加价成功"})

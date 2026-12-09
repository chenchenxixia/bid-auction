# -*- coding: utf-8 -*-
"""竞拍实时 WebSocket：事件驱动广播（加价即推送给所有在线连接），零轮询。

注意：广播基于进程内连接表。若未来多 worker / 多实例部署，
需改用 Redis pub/sub 跨进程广播；当前为单容器单进程，直接可用。
"""
import json
import os
import threading
from urllib.parse import urlparse

from flask import request, session
from flask_sock import Sock

from db import get_conn

WS_ORDER = {}   # order_id -> set(ws)   客户连接
WS_ADMIN = {}   # order_id -> set(ws)   管理员连接
_lock = threading.Lock()


def _top(conn, oid):
    o = conn.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    top = conn.execute(
        "SELECT MAX(price) p FROM bids WHERE order_id=?", (oid,)
    ).fetchone()["p"]
    cur = top if top is not None else (o["start_price"] if o else 0)
    return cur, o


def _snapshot(conn, oid):
    """管理员端完整报价快照（用于首次连接和加价后重绘报价表）。"""
    rows = conn.execute(
        "SELECT b.id, b.price, b.remark, b.created_at, b.updated_at, b.submit_count, "
        "c.cust_name, c.id AS customer_id FROM bids b JOIN customers c ON b.customer_id=c.id "
        "WHERE b.order_id=? ORDER BY b.price ASC, b.updated_at ASC", (oid,)
    ).fetchall()
    o = conn.execute("SELECT winner_bid_id FROM sales_orders WHERE id=?", (oid,)).fetchone()
    bl = [dict(x) for x in rows]
    top, _ = _top(conn, oid)
    return {
        "top": top,
        "bids": bl,
        "min_bid_id": bl[0]["id"] if bl else None,
        "max_bid_id": bl[-1]["id"] if bl else None,
        "winner_bid_id": o["winner_bid_id"] if o else None,
    }


def _broadcast(registry, oid, data):
    """锁内只拷贝连接列表，锁外发送；慢客户端不会阻塞其他广播。"""
    payload = json.dumps(data)
    with _lock:
        targets = list(registry.get(oid, ()))
    dead = []
    for ws in targets:
        try:
            ws.send(payload)
        except Exception:
            dead.append(ws)
    if dead:
        with _lock:
            bucket = registry.get(oid)
            if bucket:
                for ws in dead:
                    bucket.discard(ws)
                if not bucket:
                    registry.pop(oid, None)


def broadcast_order(oid, data):
    _broadcast(WS_ORDER, oid, data)


def broadcast_admin(oid, data):
    _broadcast(WS_ADMIN, oid, data)


def _origin_ok():
    """允许同源页面连接；如部署在特殊反代后，可用 ALLOWED_WS_ORIGINS 覆盖。"""
    origin = request.headers.get("Origin")
    if not origin:
        return True
    allowed = os.environ.get("ALLOWED_WS_ORIGINS", "")
    if allowed:
        return origin.rstrip("/") in [x.strip().rstrip("/") for x in allowed.split(",") if x.strip()]
    try:
        return urlparse(origin).netloc == request.host
    except Exception:
        return False


def _admin_view_ok(uid, role, o):
    """管理员可查看：总管理员 / 创建者 / 被授权。"""
    if role == "super":
        return True
    if o["created_by_id"] == uid:
        return True
    return str(uid) in [x for x in (o["authorized_ids"] or "").split(",") if x]


def register_sock(app):
    sock = Sock(app)

    @sock.route("/ws/order")
    def ws_order(ws):
        if not _origin_ok():
            ws.close()
            return
        uid = session.get("uid")
        conn = get_conn()
        c = conn.execute("SELECT * FROM customers WHERE id=?", (uid,)).fetchone() if uid else None
        conn.close()
        if not c or c["status"] != "active":
            ws.close()
            return
        oid = c["order_id"]
        with _lock:
            WS_ORDER.setdefault(oid, set()).add(ws)
        try:
            conn = get_conn()
            top, _ = _top(conn, oid)
            my = conn.execute("SELECT price FROM bids WHERE customer_id=?", (c["id"],)).fetchone()
            conn.close()
            ws.send(json.dumps({"top": top, "my_price": my["price"] if my else None}))
            while True:
                if ws.receive() is None:
                    break
        finally:
            with _lock:
                WS_ORDER.get(oid, set()).discard(ws)

    @sock.route("/ws/admin/order/<int:oid>")
    def ws_admin(ws, oid):
        if not _origin_ok():
            ws.close()
            return
        uid = session.get("uid")
        if not uid:
            ws.close()
            return
        conn = get_conn()
        user = conn.execute("SELECT role, status FROM users WHERE id=?", (uid,)).fetchone()
        o = conn.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
        if not user or user["status"] != "active" or user["role"] not in ("super", "sub") \
                or not o or o["status"] == "deleted" or not _admin_view_ok(uid, user["role"], o):
            conn.close()
            ws.close()
            return
        data = _snapshot(conn, oid)
        conn.close()
        with _lock:
            WS_ADMIN.setdefault(oid, set()).add(ws)
        try:
            ws.send(json.dumps(data))
            while True:
                if ws.receive() is None:
                    break
        finally:
            with _lock:
                WS_ADMIN.get(oid, set()).discard(ws)

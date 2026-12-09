# -*- coding: utf-8 -*-
"""业务公共逻辑：时间解析、报价单状态惰性刷新、临时账号生成。"""
import datetime
import secrets
import string
from werkzeug.security import generate_password_hash
from db import get_conn, now_str


def parse_dt(s):
    if not s:
        return None
    s = str(s).strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def refresh_order_status(conn, order_id):
    """惰性状态刷新：
    - active 且已过截止 -> finished
    - finished 且过截止2小时 -> 关联客户临时账号 expired
    """
    o = conn.execute("SELECT * FROM sales_orders WHERE id=?", (order_id,)).fetchone()
    if not o:
        return None
    now = datetime.datetime.now()
    changed = False
    end = parse_dt(o["bid_end_time"])
    if o["status"] == "active" and end and now > end:
        # 竞拍模式：结束时自动按最高出价中标；一口价保持（管理员手动定标）
        winner_id = o["winner_bid_id"]
        if o["mode"] == "auction":
            w = conn.execute(
                "SELECT id FROM bids WHERE order_id=? ORDER BY price DESC, updated_at ASC LIMIT 1",
                (order_id,),
            ).fetchone()
            if w:
                winner_id = w["id"]
        conn.execute(
            "UPDATE sales_orders SET status='finished', winner_bid_id=? WHERE id=?",
            (winner_id, order_id),
        )
        changed = True
    if o["status"] == "finished" and end and now > end + datetime.timedelta(hours=2):
        conn.execute(
            "UPDATE customers SET status='expired' WHERE order_id=? AND status IN ('active','disabled')",
            (order_id,),
        )
        changed = True
    if changed:
        conn.commit()
    return conn.execute("SELECT * FROM sales_orders WHERE id=?", (order_id,)).fetchone()


def gen_order_no(conn):
    """生成唯一编号：JP+年月日+6位流水（基于当日最大值，删除不复用）。"""
    d = datetime.date.today().strftime("%Y%m%d")
    prefix = "JP" + d
    row = conn.execute(
        "SELECT order_no FROM sales_orders WHERE order_no LIKE ? ORDER BY order_no DESC LIMIT 1",
        (prefix + "%",),
    ).fetchone()
    seq = (int(row["order_no"][len(prefix):]) + 1) if row else 1
    return prefix + str(seq).zfill(6)


def gen_client_no(conn):
    """客户编号自动生成：KH + 8 位流水。

    流水记录在 app_meta 高水位中，删除客户后编号不会被复用。
    """
    row = conn.execute("SELECT value FROM app_meta WHERE key='client_seq'").fetchone()
    seq = int(row["value"] or 0) if row else 0
    seq += 1
    conn.execute("INSERT INTO app_meta(key, value) VALUES('client_seq', ?) "
                 "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(seq),))
    return "KH" + str(seq).zfill(8)


def _gen_password():
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(10))


def gen_temp_account(conn, order_id, cust_name, client_id=None):
    """生成唯一临时账号+密码，插入 customers，返回 (username, plain_pwd)。"""
    username = "KF" + "".join(secrets.choice(string.digits) for _ in range(6))
    while conn.execute("SELECT id FROM customers WHERE username=?", (username,)).fetchone():
        username = "KF" + "".join(secrets.choice(string.digits) for _ in range(6))
    pwd = _gen_password()
    conn.execute(
        "INSERT INTO customers(order_id, cust_name, client_id, username, password_hash, password_plain, status, created_at) "
        "VALUES(?,?,?,?,?,?,'active',?)",
        (order_id, cust_name, client_id, username, generate_password_hash(pwd), pwd, now_str()),
    )
    return username, pwd

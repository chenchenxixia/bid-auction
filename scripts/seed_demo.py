# -*- coding: utf-8 -*-
"""生成演示数据（客户、报价单、临时账号与报价）。

用法：
    BASE_URL=http://127.0.0.1:5091 ADMIN_PASSWORD=demo-admin-pass \
        python scripts/seed_demo.py
"""
import datetime
import os

import requests

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:5091").rstrip("/")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "demo-admin-pass")


def ts(minutes):
    t = datetime.datetime.now() + datetime.timedelta(minutes=minutes)
    return t.strftime("%Y-%m-%d %H:%M")


def admin_session():
    s = requests.Session()
    r = s.post(BASE + "/api/login",
               json={"username": "admin", "password": ADMIN_PASSWORD}, timeout=10)
    r.raise_for_status()
    assert r.json()["ok"], r.json()
    return s


def add_client(s, name, remark=""):
    r = s.post(BASE + "/api/admin/clients",
               json={"client_name": name, "remark": remark}, timeout=10).json()
    assert r["ok"], r
    return r


def create_order(s, **kwargs):
    r = s.post(BASE + "/api/admin/orders", json=kwargs, timeout=10).json()
    assert r["ok"], r
    return r


def customer_session(username, password):
    s = requests.Session()
    r = s.post(BASE + "/api/login",
               json={"username": username, "password": password}, timeout=10).json()
    assert r["ok"], r
    return s


def main():
    admin = admin_session()
    clients = [
        add_client(admin, "陕西某某物资有限公司", "长期合作"),
        add_client(admin, "西安某某再生资源有限公司", "废钢采购"),
        add_client(admin, "渭南某某商贸有限公司", "化工原料"),
    ]

    auction = create_order(
        admin,
        material_name="铝板",
        spec="1060-H24",
        quantity="30",
        unit="吨",
        remark="含税出厂价，提货地点：厂区仓库",
        mode="auction",
        start_price=100,
        bid_start_time=ts(-30),
        bid_end_time=ts(300),
        customers=[{"client_id": c["id"]} for c in clients],
    )
    one_price = create_order(
        admin,
        material_name="废钢",
        spec="重型废钢",
        quantity="50",
        unit="吨",
        remark="含税到厂价",
        mode="one_price",
        bid_start_time=ts(-60),
        bid_end_time=ts(120),
        customers=[{"client_id": clients[0]["id"]}, {"client_id": clients[1]["id"]}],
    )
    create_order(
        admin,
        material_name="煤焦油",
        quantity="200",
        unit="吨",
        mode="auction",
        start_price=800,
        bid_start_time=ts(-10),
        bid_end_time=ts(180),
        customers=[{"client_id": clients[0]["id"]}, {"client_id": clients[2]["id"]}],
    )

    a = auction["accounts"]
    sa = customer_session(a[0]["username"], a[0]["password"])
    sb = customer_session(a[1]["username"], a[1]["password"])
    for delta in (1, 10):
        assert sa.post(BASE + "/api/order/auction-bid", json={"delta": delta}, timeout=10).json()["ok"]
    assert sb.post(BASE + "/api/order/auction-bid", json={"delta": 3}, timeout=10).json()["ok"]

    o = one_price["accounts"]
    so1 = customer_session(o[0]["username"], o[0]["password"])
    so2 = customer_session(o[1]["username"], o[1]["password"])
    assert so1.post(BASE + "/api/order/bid", json={"price": 2150}, timeout=10).json()["ok"]
    assert so2.post(BASE + "/api/order/bid", json={"price": 2200}, timeout=10).json()["ok"]

    print("演示数据已生成")
    print("  竞拍单：%s（%s）" % (auction["order_no"], auction["title"]))
    print("  一口价：%s（%s）" % (one_price["order_no"], one_price["title"]))
    print("  竞拍客户账号：%s / %s" % (a[0]["username"], a[0]["password"]))
    print("  竞拍客户账号：%s / %s" % (a[1]["username"], a[1]["password"]))


if __name__ == "__main__":
    main()

from helpers import add_client, admin_login, create_order, new_customer_session
import db


def test_auction_increment_and_auto_winner(client):
    admin_login(client)
    c1 = add_client(client, "竞买方A")
    c2 = add_client(client, "竞买方B")

    r = create_order(
        client,
        material_name="铝板",
        mode="auction",
        start_price=100,
        customers=[{"client_id": c1["id"]}, {"client_id": c2["id"]}],
    )
    assert r["ok"] is True
    oid = r["order_id"]
    accounts = {a["cust_name"]: a for a in r["accounts"]}

    a = new_customer_session(accounts["竞买方A"]["username"], accounts["竞买方A"]["password"])
    b = new_customer_session(accounts["竞买方B"]["username"], accounts["竞买方B"]["password"])

    assert a.post("/api/order/auction-bid", json={"delta": 1}).get_json()["current_top_price"] == 101
    assert b.post("/api/order/auction-bid", json={"delta": 3}).get_json()["current_top_price"] == 104
    assert a.post("/api/order/auction-bid", json={"delta": 10}).get_json()["current_top_price"] == 114

    # 非法幅度被拒
    assert a.post("/api/order/auction-bid", json={"delta": 2}).get_json()["ok"] is False
    # 竞拍单不允许直接定价
    assert a.post("/api/order/bid", json={"price": 200}).get_json()["ok"] is False

    detail = client.get(f"/api/admin/orders/{oid}").get_json()
    assert detail["current_top_price"] == 114
    assert len(detail["bids"]) == 2

    # 把截止时间改到过去，触发自动结束 + 最高价中标
    conn = db.get_conn()
    conn.execute("UPDATE sales_orders SET bid_end_time='2020-01-01 00:00' WHERE id=?", (oid,))
    conn.commit()
    conn.close()

    detail = client.get(f"/api/admin/orders/{oid}").get_json()
    assert detail["order"]["status"] == "finished"
    top_bid = max(detail["bids"], key=lambda x: x["price"])
    assert detail["winner_bid_id"] == top_bid["id"]


def test_one_price_rejects_auction_increment(client):
    admin_login(client)
    c1 = add_client(client, "一口价客户")
    r = create_order(client, mode="one_price", customers=[{"client_id": c1["id"]}])
    accounts = r["accounts"]
    a = new_customer_session(accounts[0]["username"], accounts[0]["password"])
    assert a.post("/api/order/auction-bid", json={"delta": 1}).get_json()["ok"] is False

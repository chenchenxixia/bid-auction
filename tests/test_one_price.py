from helpers import add_client, admin_login, create_order, new_customer_session


def test_one_price_bid_flow(client):
    admin_login(client)
    c1 = add_client(client, "甲方贸易")
    c2 = add_client(client, "乙方商贸")

    r = create_order(
        client,
        material_name="废钢",
        mode="one_price",
        customers=[{"client_id": c1["id"]}, {"client_id": c2["id"]}],
    )
    assert r["ok"] is True
    oid = r["order_id"]
    assert r["order_no"].startswith("JP")
    accounts = {a["cust_name"]: a for a in r["accounts"]}

    a = new_customer_session(accounts["甲方贸易"]["username"], accounts["甲方贸易"]["password"])
    assert a.get("/api/order").get_json()["order"]["mode"] == "one_price"

    assert a.post("/api/order/bid", json={"price": 100}).get_json()["ok"] is True
    assert a.post("/api/order/bid", json={"price": 120, "remark": "含税"}).get_json()["ok"] is True

    detail = client.get(f"/api/admin/orders/{oid}").get_json()
    bid = detail["bids"][0]
    assert bid["price"] == 120
    assert bid["submit_count"] == 2

    # 客户接口不泄露其他客户报价
    b = new_customer_session(accounts["乙方商贸"]["username"], accounts["乙方商贸"]["password"])
    order = b.get("/api/order").get_json()
    assert order["mybid"] is None
    assert "bids" not in order

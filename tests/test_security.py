from helpers import add_client, admin_login, create_order, login, new_customer_session
import db


def _create_sub(client, username, name):
    r = client.post("/api/admin/subadmins",
                    json={"username": username, "password": "sub-pass-123", "display_name": name})
    assert r.get_json()["ok"] is True
    rows = client.get("/api/admin/subadmins").get_json()["rows"]
    return next(x for x in rows if x["username"] == username)


def test_readonly_subadmin_cannot_see_temp_password(client):
    admin_login(client)
    sub_a = _create_sub(client, "sec_a", "安全子管理员A")
    sub_b = _create_sub(client, "sec_b", "安全子管理员B")

    a = client.application.test_client()
    assert login(a, "sec_a", "sub-pass-123")["ok"] is True
    cl = add_client(a, "密码可见性客户")
    r = create_order(a, material_name="密码可见性物料", customers=[{"client_id": cl["id"]}])
    oid = r["order_id"]

    own = a.get(f"/api/admin/orders/{oid}").get_json()
    assert own["can_manage"] is True
    assert own["customers"][0]["password_plain"]

    assert a.post(f"/api/admin/orders/{oid}/authorize",
                  json={"sub_ids": [sub_b["id"]]}).get_json()["ok"] is True

    b = client.application.test_client()
    assert login(b, "sec_b", "sub-pass-123")["ok"] is True
    shared = b.get(f"/api/admin/orders/{oid}").get_json()
    assert shared["can_manage"] is False
    assert shared["customers"][0]["password_plain"] is None


def test_customer_history_scoped_to_visible_orders(client):
    admin_login(client)
    sub_a = _create_sub(client, "hist_a", "历史子管理员A")
    sub_b = _create_sub(client, "hist_b", "历史子管理员B")

    a = client.application.test_client()
    assert login(a, "hist_a", "sub-pass-123")["ok"] is True
    cl = add_client(a, "历史查询客户")
    r = create_order(a, material_name="历史查询物料", customers=[{"client_id": cl["id"]}])
    assert r["ok"] is True

    b = client.application.test_client()
    assert login(b, "hist_b", "sub-pass-123")["ok"] is True
    denied = b.get("/api/admin/customer-history?cust_name=历史查询客户").get_json()
    assert denied["ok"] is True and denied["rows"] == []

    allowed = client.get("/api/admin/customer-history?cust_name=历史查询客户").get_json()
    assert allowed["ok"] is True and len(allowed["rows"]) == 1


def test_auction_winner_cannot_be_set_manually(client):
    admin_login(client)
    cl = add_client(client, "竞拍中标客户")
    r = create_order(client, material_name="竞拍中标物料", mode="auction",
                     start_price=100, customers=[{"client_id": cl["id"]}])
    oid = r["order_id"]
    acc = r["accounts"][0]
    cust = new_customer_session(acc["username"], acc["password"])
    assert cust.post("/api/order/auction-bid", json={"delta": 5}).get_json()["ok"] is True

    detail = client.get(f"/api/admin/orders/{oid}").get_json()
    bid_id = detail["bids"][0]["id"]
    res = client.post(f"/api/admin/orders/{oid}/winner", json={"bid_id": bid_id}).get_json()
    assert res["ok"] is False
    assert "自动中标" in res["message"]


def test_order_logs_exact_match(client):
    admin_login(client)
    cl = add_client(client, "日志客户")
    r = create_order(client, material_name="日志物料", customers=[{"client_id": cl["id"]}])
    oid = r["order_id"]

    conn = db.get_conn()
    for target in (f"报价单#{oid}", f"报价单#{oid}0"):
        conn.execute(
            "INSERT INTO operation_logs(ts, ip, operator_type, operator_role, operator_name, "
            "operator_id, action, target, detail) VALUES(?,?,?,?,?,?,?,?,?)",
            ("2026-01-01 00:00:00", "127.0.0.1", "admin", "super", "总管理员",
             1, "测试", target, ""),
        )
    conn.commit()
    conn.close()

    rows = client.get(f"/api/admin/orders/{oid}/logs").get_json()["rows"]
    assert rows
    assert all(x["target"] == f"报价单#{oid}" for x in rows)


def test_order_reenable_keeps_individually_disabled_account(client):
    admin_login(client)
    c1 = add_client(client, "单独停用客户")
    c2 = add_client(client, "正常客户")
    r = create_order(client, material_name="停用恢复物料",
                     customers=[{"client_id": c1["id"]}, {"client_id": c2["id"]}])
    oid = r["order_id"]
    detail = client.get(f"/api/admin/orders/{oid}").get_json()
    by_name = {c["cust_name"]: c for c in detail["customers"]}

    assert client.post(f"/api/admin/orders/{oid}/customer/{by_name['单独停用客户']['id']}/status",
                       json={"status": "disabled"}).get_json()["ok"] is True
    assert client.post(f"/api/admin/orders/{oid}/status",
                       json={"status": "disabled"}).get_json()["ok"] is True
    assert client.post(f"/api/admin/orders/{oid}/status",
                       json={"status": "active"}).get_json()["ok"] is True

    detail = client.get(f"/api/admin/orders/{oid}").get_json()
    by_name = {c["cust_name"]: c for c in detail["customers"]}
    assert by_name["单独停用客户"]["status"] == "disabled"
    assert by_name["正常客户"]["status"] == "active"


def test_api_404_returns_json(client):
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404
    assert r.is_json
    assert r.get_json()["ok"] is False


def test_server_time_and_bid_events(client):
    admin_login(client)
    cl = add_client(client, "流水客户")
    r = create_order(client, material_name="流水物料", mode="auction",
                     start_price=50, customers=[{"client_id": cl["id"]}])
    oid = r["order_id"]
    acc = r["accounts"][0]
    cust = new_customer_session(acc["username"], acc["password"])

    assert "server_time" in cust.get("/api/order").get_json()
    assert cust.post("/api/order/auction-bid", json={"delta": 1}).get_json()["ok"] is True
    assert cust.post("/api/order/auction-bid", json={"delta": 3}).get_json()["ok"] is True

    detail = client.get(f"/api/admin/orders/{oid}").get_json()
    assert isinstance(detail["server_time"], int)
    events = client.get(f"/api/admin/orders/{oid}/bid-events").get_json()["rows"]
    assert [e["delta"] for e in events] == [3, 1]
    assert [e["price"] for e in events] == [54, 51]


def test_login_rate_limit(client):
    for _ in range(5):
        data = login(client, "ghost-user", "wrong-password")
        assert data["ok"] is False
    r = client.post("/api/login", json={"username": "ghost-user", "password": "wrong-password"})
    assert r.status_code == 429

from helpers import add_client, create_order, login


def _create_sub(client, username, name):
    r = client.post("/api/admin/subadmins",
                    json={"username": username, "password": "sub-pass-123", "display_name": name})
    assert r.get_json()["ok"] is True
    rows = client.get("/api/admin/subadmins").get_json()["rows"]
    return next(x for x in rows if x["username"] == username)


def test_owner_authorize_and_manage_permissions(client):
    assert login(client, "admin", "test-admin-pass")["ok"] is True
    sub_a = _create_sub(client, "sub_a", "子管理员A")
    sub_b = _create_sub(client, "sub_b", "子管理员B")
    client.post("/api/logout")

    # A 创建报价单
    a = client.application.test_client()
    assert login(a, "sub_a", "sub-pass-123")["ok"] is True
    cl = add_client(a, "权限测试客户")
    r = create_order(a, material_name="权限测试物料", customers=[{"client_id": cl["id"]}])
    oid = r["order_id"]

    # B 默认看不到，也不能查看详情
    b = client.application.test_client()
    assert login(b, "sub_b", "sub-pass-123")["ok"] is True
    assert b.get("/api/admin/orders").get_json()["orders"] == []
    assert b.get(f"/api/admin/orders/{oid}").status_code == 403

    # A 授权 B 查看（只读）
    assert a.post(f"/api/admin/orders/{oid}/authorize",
                  json={"sub_ids": [sub_b["id"]]}).get_json()["ok"] is True
    assert len(b.get("/api/admin/orders").get_json()["orders"]) == 1
    assert b.get(f"/api/admin/orders/{oid}").status_code == 200
    assert b.put(f"/api/admin/orders/{oid}", json={"material_name": "改名"}).status_code == 403

    # 总管理员改归属给 B 后，B 可管理，A 不可见
    admin = client.application.test_client()
    assert login(admin, "admin", "test-admin-pass")["ok"] is True
    assert admin.post(f"/api/admin/orders/{oid}/owner",
                      json={"owner_id": sub_b["id"]}).get_json()["ok"] is True
    assert b.put(f"/api/admin/orders/{oid}", json={"material_name": "B改名"}).get_json()["ok"] is True
    assert a.get(f"/api/admin/orders/{oid}").status_code == 403

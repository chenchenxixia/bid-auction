from helpers import add_client, admin_login


def test_client_crud_and_numbering(client):
    admin_login(client)
    c1 = add_client(client, "客户甲")
    c2 = add_client(client, "客户乙")
    assert c1["client_no"] == "KH00000001"
    assert c2["client_no"] == "KH00000002"

    r = client.put(f"/api/admin/clients/{c1['id']}",
                   json={"client_name": "客户甲（改名）", "remark": "西安"})
    assert r.get_json()["ok"] is True

    assert client.post(f"/api/admin/clients/{c1['id']}/status",
                       json={"status": "disabled"}).get_json()["ok"] is True
    rows = client.get("/api/admin/clients?status=disabled").get_json()["clients"]
    assert [x["client_no"] for x in rows] == [c1["client_no"]]

    # 删除后编号不复用
    assert client.delete(f"/api/admin/clients/{c2['id']}").get_json()["ok"] is True
    c3 = add_client(client, "客户丙")
    assert c3["client_no"] == "KH00000003"


def test_client_name_required(client):
    admin_login(client)
    r = client.post("/api/admin/clients", json={"client_name": "  "})
    assert r.get_json()["ok"] is False

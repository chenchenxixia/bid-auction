from helpers import admin_login, login


def test_login_and_me(client):
    admin_login(client)
    me = client.get("/api/me").get_json()
    assert me["ok"] is True
    assert me["role"] == "super"

    client.post("/api/logout")
    assert client.get("/api/me").get_json()["ok"] is False


def test_wrong_password(client):
    data = login(client, "admin", "wrong-password")
    assert data["ok"] is False


def test_change_password(client):
    admin_login(client)
    r = client.post("/api/change-password",
                    json={"old_password": "test-admin-pass", "new_password": "new-pass-123"})
    assert r.get_json()["ok"] is True

    assert login(client, "admin", "test-admin-pass")["ok"] is False
    assert login(client, "admin", "new-pass-123")["ok"] is True

def login(client, username, password):
    r = client.post("/api/login", json={"username": username, "password": password})
    assert r.status_code == 200
    return r.get_json()


def admin_login(client):
    data = login(client, "admin", "test-admin-pass")
    assert data["ok"] is True and data["role"] == "super"
    return data


def add_client(client, name):
    r = client.post("/api/admin/clients", json={"client_name": name})
    assert r.get_json()["ok"] is True
    return r.get_json()


def create_order(client, **kwargs):
    body = {
        "material_name": "废钢",
        "bid_start_time": "2026-01-01 00:00",
        "bid_end_time": "2099-01-01 00:00",
        "mode": "one_price",
        "customers": [],
    }
    body.update(kwargs)
    r = client.post("/api/admin/orders", json=body)
    return r.get_json()


def new_customer_session(username, password):
    from app import app
    c = app.test_client()
    data = login(c, username, password)
    assert data["ok"] is True
    return c

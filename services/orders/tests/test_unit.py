import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import orders_app


class FakeCursor:
    def __init__(self, rows=None, single=None):
        self.rows = rows or []
        self.single = single

    def execute(self, query, params=None):
        return None

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.single

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class FakeConn:
    def __init__(self, rows=None, single=None):
        self._cursor = FakeCursor(rows=rows, single=single)

    def cursor(self, cursor_factory=None):
        return self._cursor

    def close(self):
        return None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def test_health(monkeypatch):
    monkeypatch.setattr(orders_app, "init_db", lambda: None)
    monkeypatch.setattr(orders_app, "get_connection", lambda: FakeConn(single=(1,)))
    client = orders_app.app.test_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "healthy"


def test_compute_order_checksum():
    digest = orders_app.compute_order_checksum("1:2:Saad:2999.98", iterations=10)
    assert isinstance(digest, str)
    assert len(digest) == 16


def test_list_orders(monkeypatch):
    sample = [
        {
            "id": 1,
            "product_id": 1,
            "product_name": "Cloud Laptop Pro 16",
            "quantity": 1,
            "total_price": 1499.99,
            "customer_name": "Saad Rafiq",
            "checksum": "abcdef1234567890",
            "created_at": "2026-12-18 21:00:00",
        }
    ]
    monkeypatch.setattr(orders_app, "init_db", lambda: None)
    monkeypatch.setattr(orders_app, "get_connection", lambda: FakeConn(rows=sample))
    client = orders_app.app.test_client()
    resp = client.get("/orders")
    assert resp.status_code == 200
    assert len(resp.get_json()["orders"]) == 1


def test_create_order_success_and_errors(monkeypatch):
    monkeypatch.setattr(orders_app, "init_db", lambda: None)
    monkeypatch.setattr(orders_app, "CPU_WORK_ITERS", 10)
    client = orders_app.app.test_client()

    bad = client.post("/orders", json={"product_id": 0, "quantity": 1, "customer_name": ""})
    assert bad.status_code == 400

    monkeypatch.setattr(
        orders_app.requests,
        "get",
        lambda url, timeout=5: FakeResponse(404, {"error": "Product not found"}),
    )
    not_found = client.post("/orders", json={"product_id": 999, "quantity": 1, "customer_name": "Saad"})
    assert not_found.status_code == 404

    created_row = {
        "id": 10,
        "product_id": 1,
        "product_name": "Cloud Laptop Pro 16",
        "quantity": 2,
        "total_price": 2999.98,
        "customer_name": "Saad",
        "checksum": "0123456789abcdef",
        "created_at": "2026-12-18 21:05:00",
    }
    monkeypatch.setattr(
        orders_app.requests,
        "get",
        lambda url, timeout=5: FakeResponse(200, {"id": 1, "name": "Cloud Laptop Pro 16", "price": 1499.99}),
    )
    monkeypatch.setattr(orders_app, "get_connection", lambda: FakeConn(single=created_row))
    ok = client.post("/orders", json={"product_id": 1, "quantity": 2, "customer_name": "Saad"})
    assert ok.status_code == 201
    assert ok.get_json()["total_price"] == 2999.98

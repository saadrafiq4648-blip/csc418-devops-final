import os
import sys
from unittest.mock import MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import catalog_app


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


def test_health(monkeypatch):
    monkeypatch.setattr(catalog_app, "init_db", lambda: None)
    monkeypatch.setattr(catalog_app, "get_connection", lambda: FakeConn(single=(1,)))
    client = catalog_app.app.test_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "healthy"


def test_list_products(monkeypatch):
    sample = [
        {"id": 1, "name": "Cloud Laptop Pro 16", "category": "Compute", "price": 1499.99, "stock": 25},
        {"id": 2, "name": "Mechanical Dev Keyboard", "category": "Peripherals", "price": 149.50, "stock": 60},
    ]
    monkeypatch.setattr(catalog_app, "init_db", lambda: None)
    monkeypatch.setattr(catalog_app, "get_connection", lambda: FakeConn(rows=sample))
    client = catalog_app.app.test_client()
    resp = client.get("/products")
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data["products"]) == 2
    assert data["products"][0]["name"] == "Cloud Laptop Pro 16"


def test_get_product_found_and_not_found(monkeypatch):
    monkeypatch.setattr(catalog_app, "init_db", lambda: None)
    monkeypatch.setattr(
        catalog_app,
        "get_connection",
        lambda: FakeConn(single={"id": 1, "name": "Cloud Laptop Pro 16", "category": "Compute", "price": 1499.99, "stock": 25}),
    )
    client = catalog_app.app.test_client()
    ok_resp = client.get("/products/1")
    assert ok_resp.status_code == 200
    assert ok_resp.get_json()["id"] == 1

    monkeypatch.setattr(catalog_app, "get_connection", lambda: FakeConn(single=None))
    miss_resp = client.get("/products/999")
    assert miss_resp.status_code == 404


def test_create_product_validation_and_success(monkeypatch):
    monkeypatch.setattr(catalog_app, "init_db", lambda: None)
    client = catalog_app.app.test_client()

    bad = client.post("/products", json={"name": "", "price": -5})
    assert bad.status_code == 400

    created_row = {"id": 6, "name": "USB-C Dock", "category": "Peripherals", "price": 99.0, "stock": 15}
    monkeypatch.setattr(catalog_app, "get_connection", lambda: FakeConn(single=created_row))
    ok = client.post("/products", json={"name": "USB-C Dock", "category": "Peripherals", "price": 99.0, "stock": 15})
    assert ok.status_code == 201
    assert ok.get_json()["name"] == "USB-C Dock"

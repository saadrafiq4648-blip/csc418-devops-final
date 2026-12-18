import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import frontend_app


class FakeResp:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def test_health():
    client = frontend_app.app.test_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "healthy"
    assert data["version"] == frontend_app.APP_BANNER


def test_index_renders_banner_and_products(monkeypatch):
    def fake_get(url, timeout=5):
        if url.endswith("/products"):
            return FakeResp(
                200,
                {
                    "products": [
                        {
                            "id": 1,
                            "name": "Cloud Laptop Pro 16",
                            "category": "Compute",
                            "price": 1499.99,
                            "stock": 25,
                        }
                    ]
                },
            )
        return FakeResp(200, {"orders": []})

    monkeypatch.setattr(frontend_app.requests, "get", fake_get)
    client = frontend_app.app.test_client()
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "CloudMart v1.0" in html
    assert "Cloud Laptop Pro 16" in html


def test_submit_order_json_and_form(monkeypatch):
    def fake_post(url, json=None, timeout=10):
        return FakeResp(
            201,
            {
                "id": 1,
                "product_id": 1,
                "product_name": "Cloud Laptop Pro 16",
                "quantity": 2,
                "total_price": 2999.98,
                "customer_name": "Saad Rafiq",
            },
        )

    monkeypatch.setattr(frontend_app.requests, "post", fake_post)
    client = frontend_app.app.test_client()

    json_resp = client.post(
        "/order",
        json={"product_id": 1, "quantity": 2, "customer_name": "Saad Rafiq"},
    )
    assert json_resp.status_code == 201
    assert json_resp.get_json()["id"] == 1

    form_resp = client.post(
        "/order",
        data={"product_id": "1", "quantity": "2", "customer_name": "Saad Rafiq"},
    )
    assert form_resp.status_code == 302

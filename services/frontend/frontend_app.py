import os
import requests
from flask import Flask, jsonify, redirect, render_template, request, url_for
from prometheus_flask_exporter import PrometheusMetrics

app = Flask(__name__)
metrics = PrometheusMetrics(app, group_by="endpoint")

APP_BANNER = "CloudMart v2.0"
CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog-service:5001")
ORDERS_URL = os.getenv("ORDERS_URL", "http://orders-service:5002")


@app.route("/health", methods=["GET"])
def health():
    """Return frontend health metadata including active banner version."""
    return jsonify({"status": "healthy", "service": "frontend", "version": APP_BANNER}), 200


@app.route("/", methods=["GET"])
def index():
    """Fetch catalog products and recent orders and render the CloudMart portal."""
    products = []
    orders = []
    error_msg = request.args.get("error", "")
    success_msg = request.args.get("success", "")

    try:
        cat_resp = requests.get(f"{CATALOG_URL}/products", timeout=5)
        if cat_resp.status_code == 200:
            products = cat_resp.json().get("products", [])
    except requests.RequestException as exc:
        error_msg = f"Catalog service unavailable: {exc}"

    try:
        ord_resp = requests.get(f"{ORDERS_URL}/orders", timeout=5)
        if ord_resp.status_code == 200:
            orders = ord_resp.json().get("orders", [])
    except requests.RequestException as exc:
        if not error_msg:
            error_msg = f"Orders service unavailable: {exc}"

    return render_template(
        "index.html",
        banner=APP_BANNER,
        products=products,
        orders=orders,
        error_msg=error_msg,
        success_msg=success_msg,
        pod_name=os.getenv("HOSTNAME", "local"),
    )


@app.route("/order", methods=["POST"])
def submit_order():
    """Handle HTML form or JSON order submission and forward to Orders microservice."""
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        is_json_client = True
    else:
        payload = {
            "product_id": request.form.get("product_id"),
            "quantity": request.form.get("quantity"),
            "customer_name": request.form.get("customer_name"),
        }
        is_json_client = False

    try:
        resp = requests.post(f"{ORDERS_URL}/orders", json=payload, timeout=10)
    except requests.RequestException as exc:
        if is_json_client:
            return jsonify({"error": f"Orders service unreachable: {exc}"}), 502
        return redirect(url_for("index", error=f"Orders service unreachable: {exc}"))

    if is_json_client:
        return jsonify(resp.json()), resp.status_code

    if resp.status_code == 201:
        created = resp.json()
        msg = f"Order #{created['id']} placed for {created['quantity']}x {created['product_name']} (${created['total_price']:.2f})"
        return redirect(url_for("index", success=msg))

    err = resp.json().get("error", "Order failed")
    return redirect(url_for("index", error=err))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

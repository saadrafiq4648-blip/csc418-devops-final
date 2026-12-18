import hashlib
import os
import threading
import time
import psycopg2
from psycopg2.extras import RealDictCursor
import requests
from flask import Flask, jsonify, request
from prometheus_flask_exporter import PrometheusMetrics

app = Flask(__name__)
metrics = PrometheusMetrics(app, group_by="endpoint")

DB_HOST = os.getenv("DB_HOST", "postgres-service")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "cloudmart")
DB_USER = os.getenv("DB_USER", "cloudmart")
DB_PASSWORD = os.getenv("DB_PASSWORD", "cloudmart123")
CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog-service:5001")
CPU_WORK_ITERS = int(os.getenv("CPU_WORK_ITERS", "25000"))

_db_initialized = False
_db_lock = threading.Lock()


def get_connection():
    """Open a new PostgreSQL connection using environment settings."""
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        connect_timeout=3,
    )


def init_db():
    """Lazily initialize the orders table in PostgreSQL."""
    global _db_initialized
    if _db_initialized:
        return
    with _db_lock:
        if _db_initialized:
            return
        last_err = None
        for _ in range(5):
            try:
                conn = get_connection()
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            CREATE TABLE IF NOT EXISTS orders (
                                id SERIAL PRIMARY KEY,
                                product_id INTEGER NOT NULL,
                                product_name TEXT NOT NULL,
                                quantity INTEGER NOT NULL,
                                total_price NUMERIC(10, 2) NOT NULL,
                                customer_name TEXT NOT NULL,
                                checksum TEXT NOT NULL,
                                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                            );
                            """
                        )
                conn.close()
                _db_initialized = True
                return
            except Exception as exc:
                last_err = exc
                time.sleep(1)
        raise last_err


def compute_order_checksum(payload_str, iterations=None):
    """Run configurable SHA-256 iterations to simulate order verification compute load."""
    iters = CPU_WORK_ITERS if iterations is None else int(iterations)
    digest = payload_str.encode("utf-8")
    for _ in range(max(1, iters)):
        digest = hashlib.sha256(digest).digest()
    return digest.hex()[:16]


@app.route("/health", methods=["GET"])
def health():
    """Health check endpoint verifying service and database connectivity."""
    try:
        init_db()
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
        conn.close()
        return jsonify({"status": "healthy", "service": "orders"}), 200
    except Exception as exc:
        return jsonify({"status": "unhealthy", "service": "orders", "error": str(exc)}), 503


@app.route("/orders", methods=["GET"])
def list_orders():
    """Return recent orders ordered newest first."""
    init_db()
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, product_id, product_name, quantity,
                       total_price::float AS total_price, customer_name, checksum,
                       to_char(created_at, 'YYYY-MM-DD HH24:MI:SS') AS created_at
                FROM orders
                ORDER BY id DESC
                LIMIT 25;
                """
            )
            rows = cur.fetchall()
        return jsonify({"orders": rows}), 200
    finally:
        conn.close()


@app.route("/orders", methods=["POST"])
def create_order():
    """Validate product against catalog service, compute checksum, and persist order."""
    init_db()
    data = request.get_json(silent=True) or {}
    try:
        product_id = int(data.get("product_id", 0))
        quantity = int(data.get("quantity", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "product_id and quantity must be integers"}), 400

    customer_name = (data.get("customer_name") or "").strip()
    if product_id <= 0 or quantity <= 0 or not customer_name:
        return jsonify({"error": "product_id (>0), quantity (>0), and customer_name are required"}), 400

    try:
        cat_resp = requests.get(f"{CATALOG_URL}/products/{product_id}", timeout=5)
    except requests.RequestException as exc:
        return jsonify({"error": f"Catalog service unreachable: {exc}"}), 502

    if cat_resp.status_code == 404:
        return jsonify({"error": "Product not found in catalog"}), 404
    if cat_resp.status_code != 200:
        return jsonify({"error": "Catalog validation error"}), 502

    product = cat_resp.json()
    unit_price = float(product["price"])
    total_price = round(unit_price * quantity, 2)
    checksum = compute_order_checksum(f"{product_id}:{quantity}:{customer_name}:{total_price}")

    conn = get_connection()
    try:
        with conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO orders (product_id, product_name, quantity, total_price, customer_name, checksum)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id, product_id, product_name, quantity,
                              total_price::float AS total_price, customer_name, checksum,
                              to_char(created_at, 'YYYY-MM-DD HH24:MI:SS') AS created_at;
                    """,
                    (product_id, product["name"], quantity, total_price, customer_name, checksum),
                )
                row = cur.fetchone()
        return jsonify(row), 201
    finally:
        conn.close()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5002)

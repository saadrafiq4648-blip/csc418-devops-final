import os
import threading
import time
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, jsonify, request
from prometheus_flask_exporter import PrometheusMetrics

app = Flask(__name__)
metrics = PrometheusMetrics(app, group_by="endpoint")

DB_HOST = os.getenv("DB_HOST", "postgres-service")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "cloudmart")
DB_USER = os.getenv("DB_USER", "cloudmart")
DB_PASSWORD = os.getenv("DB_PASSWORD", "cloudmart123")

SEED_PRODUCTS = [
    ("Cloud Laptop Pro 16", "Compute", 1499.99, 25),
    ("Mechanical Dev Keyboard", "Peripherals", 149.50, 60),
    ("4K UltraWide Monitor", "Displays", 649.00, 18),
    ("Noise-Canceling Headset", "Audio", 229.99, 40),
    ("NVMe 2TB Enterprise SSD", "Storage", 189.00, 55),
]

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
    """Lazily initialize the products table and seed initial CloudMart items."""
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
                            CREATE TABLE IF NOT EXISTS products (
                                id SERIAL PRIMARY KEY,
                                name TEXT NOT NULL,
                                category TEXT NOT NULL,
                                price NUMERIC(10, 2) NOT NULL,
                                stock INTEGER NOT NULL DEFAULT 0
                            );
                            """
                        )
                        cur.execute("SELECT COUNT(*) FROM products;")
                        count = cur.fetchone()[0]
                        if count == 0:
                            cur.executemany(
                                "INSERT INTO products (name, category, price, stock) VALUES (%s, %s, %s, %s);",
                                SEED_PRODUCTS,
                            )
                conn.close()
                _db_initialized = True
                return
            except Exception as exc:
                last_err = exc
                time.sleep(1)
        raise last_err


@app.route("/health", methods=["GET"])
def health():
    """Health check endpoint verifying service and database readiness."""
    try:
        init_db()
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
        conn.close()
        return jsonify({"status": "healthy", "service": "catalog"}), 200
    except Exception as exc:
        return jsonify({"status": "unhealthy", "service": "catalog", "error": str(exc)}), 503


@app.route("/products", methods=["GET"])
def list_products():
    """Return all products ordered by ID."""
    init_db()
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT id, name, category, price::float AS price, stock FROM products ORDER BY id ASC;")
            rows = cur.fetchall()
        return jsonify({"products": rows}), 200
    finally:
        conn.close()


@app.route("/products/<int:product_id>", methods=["GET"])
def get_product(product_id):
    """Return a single product by ID or 404 if not found."""
    init_db()
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT id, name, category, price::float AS price, stock FROM products WHERE id = %s;",
                (product_id,),
            )
            row = cur.fetchone()
        if not row:
            return jsonify({"error": "Product not found"}), 404
        return jsonify(row), 200
    finally:
        conn.close()


@app.route("/products", methods=["POST"])
def create_product():
    """Create a new product entry in the catalog database."""
    init_db()
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    category = (data.get("category") or "General").strip()
    price = data.get("price")
    stock = data.get("stock", 10)

    if not name or price is None or float(price) <= 0:
        return jsonify({"error": "Valid product name and positive price are required"}), 400

    conn = get_connection()
    try:
        with conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO products (name, category, price, stock)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id, name, category, price::float AS price, stock;
                    """,
                    (name, category, float(price), int(stock)),
                )
                row = cur.fetchone()
        return jsonify(row), 201
    finally:
        conn.close()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)

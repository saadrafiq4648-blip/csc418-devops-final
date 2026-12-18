import random
from locust import HttpUser, between, task


class CloudMartUser(HttpUser):
    wait_time = between(0.2, 0.8)

    @task(3)
    def view_storefront(self):
        self.client.get("/", name="GET /")

    @task(2)
    def submit_order(self):
        payload = {
            "product_id": random.randint(1, 5),
            "quantity": random.randint(1, 3),
            "customer_name": f"LocustUser-{random.randint(100, 999)}",
        }
        self.client.post("/order", json=payload, name="POST /order")

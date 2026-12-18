import os
import requests
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

APP_URL = os.getenv("APP_URL", "http://localhost:15000")


def test_health_endpoint():
    """Verify the frontend /health endpoint reports healthy."""
    resp = requests.get(f"{APP_URL}/health", timeout=5)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert "CloudMart" in data["version"]


def test_homepage_loads_and_displays_products(driver):
    """Verify homepage renders CloudMart banner and 5 seeded catalog products."""
    driver.get(APP_URL)
    banner = driver.find_element(By.ID, "app-banner").text
    assert "CloudMart v9.9" in banner
    rows = driver.find_elements(By.CSS_SELECTOR, "#products-table tbody tr.product-row")
    assert len(rows) >= 5


def test_submit_order_workflow(driver):
    """Verify submitting an order through the web form persists in Recent Orders."""
    driver.get(APP_URL)
    select = Select(driver.find_element(By.ID, "product_id"))
    select.select_by_index(0)

    qty_input = driver.find_element(By.ID, "quantity")
    qty_input.clear()
    qty_input.send_keys("2")

    customer_input = driver.find_element(By.ID, "customer_name")
    customer_input.clear()
    customer_input.send_keys("Selenium Tester")

    driver.find_element(By.ID, "order-submit").click()

    WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.ID, "flash-success"))
    )
    orders_text = driver.find_element(By.ID, "orders-table").text
    assert "Selenium Tester" in orders_text

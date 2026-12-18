import os
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options


@pytest.fixture(scope="function")
def driver(request):
    """Create a headless Chrome WebDriver and attach it to the test node."""
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1440,900")
    chrome_bin = os.getenv("CHROME_BIN")
    if chrome_bin:
        options.binary_location = chrome_bin

    web_driver = webdriver.Chrome(options=options)
    web_driver.implicitly_wait(10)
    request.node._driver = web_driver
    yield web_driver
    web_driver.quit()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Capture a PNG screenshot into screenshots/<test_name>.png on test failure."""
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" and report.failed:
        web_driver = getattr(item, "_driver", None)
        if web_driver is not None:
            os.makedirs("screenshots", exist_ok=True)
            screenshot_path = os.path.join("screenshots", f"{item.name}.png")
            web_driver.save_screenshot(screenshot_path)

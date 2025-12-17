"""Utilities for configuring Selenium WebDriver."""
from __future__ import annotations

from selenium import webdriver
from selenium.webdriver.chrome.service import Service as ChromeService
from webdriver_manager.chrome import ChromeDriverManager


def get_driver(headless: bool = True) -> webdriver.Chrome:
    """Return a configured Chrome WebDriver instance."""
    service = ChromeService(ChromeDriverManager().install())
    options = webdriver.ChromeOptions()
    if headless:
        options.add_argument("--headless=new")  # newer headless mode is nicer
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-infobars")
    options.add_argument("--log-level=3")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36"
    )

    driver = webdriver.Chrome(service=service, options=options)

    # Enable Chrome DevTools Protocol Network domain so we can set headers
    driver.execute_cdp_cmd("Network.enable", {})

    return driver


def set_weee_location(driver: webdriver.Chrome, zipcode: str, store: str = "cn") -> None:
    """
    Configure Weee location for this Selenium session via extra HTTP headers.

    These headers are what you saw in the HAR:
      - weee-zipcode: <zip>
      - zipcode: <zip>
      - weee-store: cn   (Chinese store in your HAR)
    """
    driver.execute_cdp_cmd(
        "Network.setExtraHTTPHeaders",
        {
            "headers": {
                "weee-zipcode": zipcode,
                "zipcode": zipcode,
                "weee-store": store,
            }
        },
    )
    print(f"[location] Using zipcode={zipcode}, store={store}")

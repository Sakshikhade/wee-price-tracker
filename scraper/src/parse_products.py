"""Parsing helpers that encapsulate the scraping logic."""
from __future__ import annotations

import json
import random
import re
import time
from typing import Dict, List, Tuple

from bs4 import BeautifulSoup
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

SELLER_PATTERNS = [
    re.compile(r"The products sold by\s+([A-Za-z0-9 '&-]+)", re.IGNORECASE),
    re.compile(r"\bsold by\s+([A-Za-z0-9 '&-]+)", re.IGNORECASE),
    re.compile(r"Ships from\s+([A-Za-z0-9 '&-]+)", re.IGNORECASE),
]


def split_name_and_size(title: str) -> Tuple[str, str]:
    """Split a product title into a base name and separate size text."""
    match = re.search(r"\d", title)
    if match:
        idx = match.start()
        base = title[:idx].strip(" ,-/")
        size = title[idx:].strip()
    else:
        base = title.strip()
        size = ""
    return base, size


def extract_seller_name_from_html(html: str) -> str | None:
    """Best-effort extraction of seller name from a Weee product page."""
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)

    for pattern in SELLER_PATTERNS:
        match = pattern.search(text)
        if match:
            seller = match.group(1).strip()
            for trailing in ("are", "is"):
                if seller.lower().endswith(f" {trailing}"):
                    seller = seller[: -len(trailing) - 1]
            return seller
    return None


class ProductParser:
    """Encapsulates the DOM parsing logic for Weee! search results."""

    PRODUCT_TITLE_TESTID = "wid-product-card-title"
    PRODUCT_PRICE_TESTID = "wid-product-card-price"

    def __init__(self, driver, base_url: str):
        self.driver = driver
        self.base_url = base_url.rstrip("/")
        self.wait = WebDriverWait(driver, 15)

    def _click_if_present(self, locator, label: str, timeout: int = 5) -> bool:
        try:
            element = WebDriverWait(self.driver, timeout).until(
                EC.element_to_be_clickable(locator)
            )
            element.click()
            # print(f"[dismiss] Clicked {label}.")
            return True
        except TimeoutException:
            # print(f"[dismiss] {label} not present, skipping.")
            return False

    def _dismiss_overlays(self) -> None:
        self._click_if_present((By.ID, "onetrust-accept-btn-handler"), "cookie banner")
        self._click_if_present((By.CSS_SELECTOR, 'button[data-testid="wid-modal-btn-close"]'), "FTU dialog")

    def _wait_for_product_anchors(self, label: str = "default", timeout: int = 15) -> bool:
        locator = (By.CSS_SELECTOR, 'a[href*="/en/product/"]')
        try:
            WebDriverWait(self.driver, timeout).until(
                EC.presence_of_all_elements_located(locator)
            )
            # print(f"[{label}] Product anchors detected.")
            return True
        except TimeoutException:
            print(f"[{label}] Timed out waiting for ProductCard elements.")
            return False

    def _capture_debug_state(self, label: str):
        html = self.driver.page_source
        # print(f"[{label}] HTML length: {len(html)} characters")
        soup = BeautifulSoup(html, "html.parser")
        anchors = [
            anchor for anchor in soup.select('a[href*="/en/product/"]') if anchor.get("href")
        ]
        # print(f"[{label}] Parsed {len(anchors)} product anchors.")

        data_script = soup.find("script", id="__NEXT_DATA__")
        if data_script and data_script.string:
            try:
                payload = json.loads(data_script.string)
                props = payload.get("props", {})
                page_props = props.get("pageProps", {})
                dehydrated = page_props.get("dehydratedState")
                if dehydrated:
                    _ = [q.get("queryKey") for q in dehydrated.get("queries", [])]
            except json.JSONDecodeError as decode_err:
                print(f"[{label}] Failed to parse __NEXT_DATA__: {decode_err}")
        else:
            print(f"[{label}] No __NEXT_DATA__ script found in snapshot.")

        if not anchors:
            snapshot_path = f"debug_{label}.html"
            try:
                with open(snapshot_path, "w", encoding="utf-8") as debug_file:
                    debug_file.write(html)
                # print(f"[{label}] Saved HTML snapshot to {snapshot_path} for manual inspection.")
            except OSError as save_err:
                print(f"[{label}] Could not save HTML snapshot: {save_err}")

        return anchors, soup

    def _extract_card_field(self, anchor, data_testid: str) -> str:
        target = anchor.select_one(f'[data-testid="{data_testid}"]')
        if target:
            return target.get_text(" ", strip=True)
        return ""

    def get_top_product_links(self, search_term: str) -> List[Dict[str, str]]:
        print(f"\nSearching for '{search_term}'...")
        encoded = search_term.replace(" ", "%20")
        search_url = f"{self.base_url}/search?keyword={encoded}"
        self.driver.get(search_url)
        self._dismiss_overlays()

        debug_label = f"{search_term.replace(' ', '_')}_initial"
        if not self._wait_for_product_anchors(debug_label):
            anchors, _ = self._capture_debug_state(debug_label)
            if not anchors:
                print(f"  No products rendered for '{search_term}'. Moving on.")
                return []
        else:
            time.sleep(random.uniform(1, 2))
            anchors, _ = self._capture_debug_state(debug_label)

        if not anchors:
            print(f"  No products found for '{search_term}'.")
            return []

        # print(f"  Found {len(anchors)} raw product anchors. Parsing entries…")
        product_infos: List[Dict[str, str]] = []
        for anchor in anchors:
            href = anchor["href"]
            absolute = href if href.startswith("http") else f"{self.base_url}{href}"
            title = self._extract_card_field(anchor, self.PRODUCT_TITLE_TESTID)
            if not title:
                aria_label = anchor.get("aria-label") or ""
                title = aria_label.strip() or anchor.get_text(" ", strip=True) or "Unnamed product"

            price_text = self._extract_card_field(anchor, self.PRODUCT_PRICE_TESTID)
            if not price_text:
                fallback_text = anchor.get_text(" ", strip=True)
                price_match = re.search(r"\$\d[\d\.,]*", fallback_text)
                price_text = price_match.group(0) if price_match else "Not available"

            base_name, size = split_name_and_size(title)
            seller_name = extract_seller_name_from_html(anchor.prettify())

            product_infos.append(
                {
                    "url": absolute,
                    "search_term": search_term,
                    "name": base_name,
                    "size": size,
                    "raw_title": title,
                    "price": price_text,
                    "seller": seller_name or "Snap Store",
                    "reviews": [],
                }
            )

        sample_names = [info["name"] for info in product_infos[:3]]
        print(f"  Prepared {len(product_infos)} entries. Sample titles: {sample_names}")
        return product_infos

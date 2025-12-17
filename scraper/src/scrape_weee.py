"""Main entrypoint for the scraper."""
from __future__ import annotations

from config import settings
from parse_products import ProductParser
from selenium_driver import get_driver, set_weee_location
from write_dynamodb import save_prices_ddb, save_products_ddb
from write_sqlite import process_scraped_data, setup_database


def main() -> None:
    setup_database(settings.sqlite_db_path)

    driver = get_driver(headless=settings.headless)
    parser = ProductParser(driver, settings.base_url)

    try:
        for zip_code in settings.get_zip_codes():
            set_weee_location(driver, zipcode=zip_code)
            for search_term in settings.get_products():
                products = parser.get_top_product_links(search_term)
                if not products:
                    continue

                for details in products:
                    details["zip_code"] = zip_code
                    process_scraped_data(details, settings.sqlite_db_path)

                save_products_ddb(products)
                save_prices_ddb(products)
    finally:
        print("\nClosing the web scraper.")
        driver.quit()


if __name__ == "__main__":
    main()

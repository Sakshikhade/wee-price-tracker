"""Persistence helpers for writing scraped data to SQLite."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict


def setup_database(db_path: str) -> None:
    """Create the SQLite database and ensure tables exist."""
    path = Path(db_path)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)

    print("Connecting to the database...")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            search_term TEXT NOT NULL,
            name TEXT NOT NULL,
            size TEXT NOT NULL DEFAULT '',
            seller TEXT NOT NULL DEFAULT '',
            zip_code TEXT NOT NULL DEFAULT '',
            current_price TEXT,
            url TEXT NOT NULL,
            last_checked TIMESTAMP,
            UNIQUE(name, size, seller, zip_code)
        )
        """
    )

# Reviews table is currently unused; defined for future expansion
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            review_text TEXT NOT NULL,
            UNIQUE(product_id, review_text),
            FOREIGN KEY (product_id) REFERENCES products (id)
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS price_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            size TEXT NOT NULL DEFAULT '',
            seller TEXT NOT NULL DEFAULT '',
            zip_code TEXT NOT NULL DEFAULT '',
            price TEXT NOT NULL,
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES products (id)
        )
        """
    )

    conn.commit()
    conn.close()
    print("Database is ready.")


def process_scraped_data(product_info: Dict[str, str], db_path: str) -> None:
    """Insert or update product rows and maintain price history."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    current_time = datetime.now()
    product_name = product_info["name"]
    product_size = product_info.get("size", "") or ""
    seller_name = product_info.get("seller", "") or ""
    zip_code = product_info.get("zip_code", "") or ""
    product_url = product_info["url"]
    new_price = product_info["price"]

    cursor.execute(
        """
        SELECT id, current_price
        FROM products
        WHERE name = ? AND size = ? AND seller = ? AND zip_code = ?
        """,
        (product_name, product_size, seller_name, zip_code),
    )
    result = cursor.fetchone()

    if result:
        product_id, old_price = result
        size_display = f" ({product_size})" if product_size else ""
        seller_display = f" - {seller_name}" if seller_name else ""
        zip_display = f" [{zip_code}]" if zip_code else ""
        # print(f"  > '{product_name}'{size_display}{zip_display} already exists in DB.")
        if new_price != old_price:
            print(f"    - PRICE CHANGE DETECTED! Old: {old_price}, New: {new_price}")
            try:
                if float(new_price.replace('$', '')) < float((old_price or '0').replace('$', '')):
                    print("\n    *** PRICE DROP ALERT! ***\n")
            except (ValueError, TypeError):
                pass

            cursor.execute(
                """
                UPDATE products
                SET current_price = ?, last_checked = ?, url = ?
                WHERE id = ?
                """,
                (new_price, current_time, product_url, product_id),
            )
            cursor.execute(
                """
                INSERT INTO price_history (product_id, size, seller, zip_code, price, scraped_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (product_id, product_size, seller_name, zip_code, new_price, current_time),
            )
        else:
            # print("    - Price is unchanged.")
            cursor.execute(
                "UPDATE products SET last_checked = ?, url = ? WHERE id = ?",
                (current_time, product_url, product_id),
            )
    else:
        seller_display = f" - {seller_name}" if seller_name else ""
        zip_display = f" [{zip_code}]" if zip_code else ""
        # print(f"  > New product found: '{product_name}'{f' ({product_size})' if product_size else ''}{seller_display}{zip_display}. Saving to DB.")
        cursor.execute(
            """
            INSERT INTO products (search_term, name, size, seller, zip_code, current_price, url, last_checked)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                product_info["search_term"],
                product_name,
                product_size,
                seller_name,
                zip_code,
                new_price,
                product_url,
                current_time,
            ),
        )
        product_id = cursor.lastrowid

        cursor.execute(
            """
            INSERT INTO price_history (product_id, size, seller, zip_code, price, scraped_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (product_id, product_size, seller_name, zip_code, new_price, current_time),
        )

        if product_info.get("reviews"):
            for review in product_info["reviews"]:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO reviews (product_id, review_text)
                    VALUES (?, ?)
                    """,
                    (product_id, review),
                )

    conn.commit()
    conn.close()

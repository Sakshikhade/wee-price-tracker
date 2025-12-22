"""Helpers for deriving DynamoDB keys used by the backend."""

def make_product_key(name: str, size: str, seller: str, zip_code: str) -> str:
    """
    Build the unique product key.

    The key mirrors the historical SQLite UNIQUE constraint.
    """
    parts = [name.strip(), size.strip(), seller.strip(), zip_code.strip()]
    return " | ".join(parts)


def make_search_zip(search_term: str, zip_code: str) -> str:
    """Construct the GSI partition key for a search term + zip combination."""
    return f"{search_term.strip()}#{zip_code.strip()}"


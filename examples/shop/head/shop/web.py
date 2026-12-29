from shop.catalog import PRODUCTS
from shop.checkout import place_order


def catalog_page() -> list[str]:
    return [item["name"] for item in PRODUCTS.values()]


def checkout_page(lines: list[tuple[str, int]], token: str) -> dict:
    return place_order(lines, token)

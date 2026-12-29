from shop.catalog import PRODUCTS

STOCK = {sku: 8 for sku in PRODUCTS}


def available(sku: str) -> int:
    return STOCK.get(sku, 0)


def take(sku: str, n: int) -> None:
    if available(sku) < n:
        raise ValueError(f"{sku} is out of stock")
    STOCK[sku] -= n

from shop.inventory import STOCK, available


def restock(sku: str, n: int) -> int:
    STOCK[sku] = available(sku) + n
    return STOCK[sku]

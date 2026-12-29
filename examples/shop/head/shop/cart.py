from shop.catalog import price
from shop.inventory import available, take


def add(lines: list[tuple[str, int]], sku: str, n: int) -> list[tuple[str, int]]:
    if available(sku) < n:
        raise ValueError(f"only {available(sku)} of {sku} left")
    take(sku, n)
    return lines + [(sku, n)]


def total(lines: list[tuple[str, int]]) -> int:
    return sum(price(sku) * n for sku, n in lines)

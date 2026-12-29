PRODUCTS = {
    "notebook": {"name": "Notebook", "cents": 1200},
    "pen": {"name": "Pen", "cents": 250},
}


def price(sku: str) -> int:
    return PRODUCTS[sku]["cents"]

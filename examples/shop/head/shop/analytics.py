from shop.catalog import PRODUCTS
from shop.payments import charge
from shop.web import catalog_page


def daily(token: str) -> dict:
    charged = charge(sum(item["cents"] for item in PRODUCTS.values()), token)
    return {"skus": catalog_page(), "charge": charged}

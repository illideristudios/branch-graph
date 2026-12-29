from shop.cart import total
from shop.payments import charge


def place_order(lines: list[tuple[str, int]], token: str) -> dict:
    amount = total(lines)
    receipt = charge(amount, token)
    return {"lines": lines, "cents": amount, "status": receipt["status"]}

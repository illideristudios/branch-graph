from shop.cart import total


def place_order(lines: list[tuple[str, int]]) -> dict:
    amount = total(lines)
    return {"lines": lines, "cents": amount, "status": "unpaid"}

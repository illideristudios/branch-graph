def charge(cents: int, token: str) -> dict:
    if cents <= 0:
        raise ValueError("nothing to charge")
    if not token:
        raise ValueError("missing payment token")
    return {"cents": cents, "token": token, "status": "captured"}

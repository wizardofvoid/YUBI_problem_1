from .parsing import parse_request
from .pricing import price

def value(raw: dict) -> dict:
    return price(parse_request(raw))

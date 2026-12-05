import math
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from .errors import BondError

def estimate(raw: dict) -> dict:
    allowed = {"reference_price", "reference_quantity", "proposed_price", "elasticity"}
    if not isinstance(raw, dict) or set(raw) != allowed: raise BondError("INVALID_DEMAND_INPUT", "Demand requires exactly reference_price, reference_quantity, proposed_price and elasticity")
    if any(type(raw[k]) not in (int, float, Decimal) for k in allowed):
        raise BondError("INVALID_DEMAND_INPUT", "Demand values must be numbers")
    try: p0, q0, p, e = (float(raw[k]) for k in ("reference_price", "reference_quantity", "proposed_price", "elasticity"))
    except (OverflowError, ValueError): raise BondError("INVALID_DEMAND_INPUT", "Demand values must be finite numbers")
    if not all(math.isfinite(x) for x in (p0, q0, p, e)) or p0 <= 0 or q0 < 0 or p <= 0 or e < 0: raise BondError("INVALID_DEMAND_INPUT", "Demand values are outside their supported ranges")
    relative_change = (p - p0) / p0 if 0.5 * p0 <= p <= 1.5 * p0 else None
    log_ratio = math.log1p(relative_change) if relative_change is not None else math.log(p) - math.log(p0)
    log_quantity_ratio = -e * log_ratio
    try:
        quantity = q0 * math.exp(log_quantity_ratio)
        result = {
            "estimated_quantity": quantity,
            "price_change_percent": 100 * math.expm1(log_ratio),
            "demand_change_percent": 100 * math.expm1(log_quantity_ratio),
            "scenario_revenue": p * quantity,
            "slope": -e * quantity / p,
        }
    except OverflowError: raise BondError("NUMERICAL_OVERFLOW", "Demand calculation overflowed")
    if not all(math.isfinite(value) for value in result.values()):
        raise BondError("NUMERICAL_OVERFLOW", "Demand calculation overflowed")
    with localcontext() as ctx:
        ctx.prec = 400
        result["scenario_revenue"] = float(Decimal(result["scenario_revenue"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))
    return result

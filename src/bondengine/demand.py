import math
from .errors import BondError

def estimate(raw: dict) -> dict:
    allowed = {"reference_price", "reference_quantity", "proposed_price", "elasticity"}
    if not isinstance(raw, dict) or set(raw) != allowed: raise BondError("INVALID_DEMAND_INPUT", "Demand requires exactly reference_price, reference_quantity, proposed_price and elasticity")
    try: p0, q0, p, e = (float(raw[k]) for k in ("reference_price", "reference_quantity", "proposed_price", "elasticity"))
    except (TypeError, ValueError): raise BondError("INVALID_DEMAND_INPUT", "Demand values must be numbers")
    if not all(math.isfinite(x) for x in (p0, q0, p, e)) or p0 <= 0 or q0 < 0 or p <= 0 or e < 0: raise BondError("INVALID_DEMAND_INPUT", "Demand values are outside their supported ranges")
    try: change_factor = math.exp(-e * math.log(p / p0)); quantity = q0 * change_factor
    except OverflowError: raise BondError("NUMERICAL_OVERFLOW", "Demand calculation overflowed")
    return {"estimated_quantity": quantity, "price_change_percent": 100 * math.expm1(math.log(p / p0)), "demand_change_percent": 100 * math.expm1(-e * math.log(p / p0)), "scenario_revenue": p * quantity, "slope": -e * quantity / p}

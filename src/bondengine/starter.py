"""Small regular-bond demo, deliberately narrower than the final specification."""

import calendar
from datetime import date
from math import fsum, isfinite


def _shift_months(anchor: date, months: int) -> date:
    month_index = anchor.year * 12 + anchor.month - 1 + months
    year, zero_month = divmod(month_index, 12)
    month = zero_month + 1
    day = min(anchor.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def price_bond(raw: dict) -> dict:
    required = {"instrument_id", "face_value", "coupon_rate", "coupon_frequency", "issue_date", "maturity_date", "settlement_date", "yield", "day_count_convention", "business_day_convention"}
    if set(raw) != required:
        raise ValueError(f"Expected exactly these fields: {', '.join(sorted(required))}")
    if raw["day_count_convention"] != "ACT_365_FIXED" or raw["business_day_convention"] != "UNADJUSTED":
        raise ValueError("Starter supports ACT_365_FIXED and UNADJUSTED only")
    if not isinstance(raw["instrument_id"], str) or not raw["instrument_id"]:
        raise ValueError("instrument_id must be a nonempty string")
    frequency = raw["coupon_frequency"]
    if type(frequency) is not int or frequency not in (1, 2):
        raise ValueError("Starter supports annual or semiannual coupons only")
    face, coupon_rate, yield_rate = (raw[k] for k in ("face_value", "coupon_rate", "yield"))
    if any(type(v) not in (int, float) or not isfinite(v) for v in (face, coupon_rate, yield_rate)):
        raise ValueError("Face, coupon and yield must be finite numbers")
    if face <= 0 or coupon_rate < 0 or not (-0.5 <= yield_rate <= 10):
        raise ValueError("Face, coupon or yield outside supported range")
    issue, maturity, settlement = (date.fromisoformat(raw[k]) for k in ("issue_date", "maturity_date", "settlement_date"))
    if not issue <= settlement < maturity:
        raise ValueError("Settlement must be between issue and maturity")
    step = 12 // frequency
    dates = [maturity]
    current = maturity
    while current > issue:
        current = _shift_months(maturity, -step * len(dates))
        dates.append(current)
    dates.reverse()
    if dates[0] != issue or any(_shift_months(maturity, -step * i) != d for i, d in enumerate(reversed(dates))):
        raise ValueError("Starter requires a regular maturity-anchored schedule")
    upcoming = [(i, d) for i, d in enumerate(dates[1:], 1) if d > settlement]
    coupon = face * coupon_rate / frequency
    period_start = max(d for d in dates if d <= settlement)
    period_index = dates.index(period_start)
    period_fraction = (settlement - period_start).days / (dates[period_index + 1] - period_start).days
    dirty = fsum(
        (coupon + (face if d == maturity else 0))
        * (1 + yield_rate / frequency) ** -(i - period_index - period_fraction)
        for i, d in upcoming
    )
    accrued = coupon * period_fraction
    dirty_display = round(dirty, 2)
    accrued_display = round(accrued, 2)
    return {"instrument_id": raw["instrument_id"], "clean_price": round(dirty_display - accrued_display, 2), "dirty_price": dirty_display, "accrued_interest": accrued_display, "remaining_cash_flows": len(upcoming), "pricing_method": "STARTER_REGULAR_YIELD"}

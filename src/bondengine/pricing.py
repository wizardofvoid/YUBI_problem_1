import calendar, math
from datetime import date
from math import fsum
from .errors import BondError
from .models import Request

def add_months(anchor: date, months: int, eom: bool = False) -> date:
    index = anchor.year * 12 + anchor.month - 1 + months
    year, month0 = divmod(index, 12); month = month0 + 1
    last = calendar.monthrange(year, month)[1]
    month_end_anchor = anchor.day == calendar.monthrange(anchor.year, anchor.month)[1]
    return date(year, month, last if eom and month_end_anchor else min(anchor.day, last))

def _schedule(req: Request) -> list[date]:
    i = req.instrument; step = 12 // i.coupon_frequency
    dates = [i.maturity_date]; n = 1
    while dates[-1] > i.accrual_start_date:
        dates.append(add_months(i.maturity_date, -step * n, i.end_of_month)); n += 1
        if len(dates) > 1201: raise BondError("INVALID_INSTRUMENT", "Schedule exceeds supported flow bound")
    dates.reverse()
    if dates[0] != i.accrual_start_date: raise BondError("INVALID_INSTRUMENT", "Phase 1 requires a regular schedule anchored at issue date")
    return dates

def price(req: Request) -> dict:
    i = req.instrument; dates = _schedule(req); s = req.settlement_date
    period_index = max(k for k, d in enumerate(dates[:-1]) if d <= s)
    period_days = (dates[period_index + 1] - dates[period_index]).days
    fraction = (s - dates[period_index]).days / period_days
    coupon = i.face_value * i.coupon_rate / i.coupon_frequency
    flows = [(k, d, coupon + (i.redemption_amount if d == i.maturity_date else 0.0)) for k, d in enumerate(dates[1:], 1) if d > s]
    if not flows: raise BondError("INVALID_SETTLEMENT", "No buyer-owned cash flows remain")
    exponents = [k - period_index - fraction for k, _, _ in flows]
    amounts = [amount for _, _, amount in flows]
    lb = math.log1p(req.yield_value / req.compounding_frequency)
    dirty = fsum(amount * math.exp(-w * lb) for amount, w in zip(amounts, exponents))
    accrued = coupon * fraction
    dirty_per_100 = dirty / i.face_value * 100; accrued_per_100 = accrued / i.face_value * 100; clean_per_100 = dirty_per_100 - accrued_per_100
    result = {"instrument_id": i.instrument_id, "settlement_date": s.isoformat(), "market_snapshot_id": req.snapshot_id, "pricing_method": "YIELD", "clean_price": clean_per_100 * i.face_value / 100, "dirty_price": dirty, "accrued_interest": accrued, "clean_price_per_100": clean_per_100, "dirty_price_per_100": dirty_per_100, "yield_to_maturity": req.yield_value, "macaulay_duration": None, "modified_duration": None, "convexity": None, "dv01": None, "dv01_per_100": None, "remaining_cash_flows": len(flows), "conventions_used": {"day_count_convention": i.day_count_convention, "business_day_convention": i.business_day_convention, "yield_basis": req.yield_basis, "compounding_frequency": req.compounding_frequency, "defaults_applied": ["accrual_start_date", "redemption_amount", "business_day_convention", "yield_basis", "compounding_frequency"]}}
    if req.trace: result["pricing_trace"] = [{"contractual_date": d.isoformat(), "amount": amount, "discount_time": w} for (_, d, amount), w in zip(flows, exponents)]
    return result

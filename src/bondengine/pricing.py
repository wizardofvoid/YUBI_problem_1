import calendar, math
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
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

def _evaluate(amounts, exponents, y, m):
    lb = math.log1p(y / m)
    try:
        pvs = tuple(a * math.exp(-w * lb) for a, w in zip(amounts, exponents))
    except OverflowError as exc:
        raise BondError("NUMERICAL_OVERFLOW", "Discounted cash flow overflowed") from exc
    return fsum(pvs), pvs

def _log_price(amounts, exponents, y, m):
    base = math.log1p(y / m)
    terms = [math.log(amount) - w * base for amount, w in zip(amounts, exponents) if amount > 0]
    if not terms:
        raise BondError("INVALID_MARKET_DATA", "Cash flows have no positive amount")
    top = max(terms)
    return top + math.log(fsum(math.exp(term - top) for term in terms))

def _solve(target, amounts, exponents, m):
    if not math.isfinite(target) or target <= 0:
        raise BondError("INVALID_MARKET_DATA", "Dirty target price must be positive and finite", "market.price")
    if not any(w > 0 for w in exponents):
        raise BondError("INVALID_SETTLEMENT", "Price does not depend on yield")
    log_target = math.log(target)
    def g(y): return _log_price(amounts, exponents, y, m) - log_target
    lo, hi = -0.5, 10.0; flo, fhi = g(lo), g(hi)
    if flo == 0: return lo, 0, flo
    if fhi == 0: return hi, 0, fhi
    if flo < 0 or fhi > 0: raise BondError("INVALID_YIELD_DOMAIN", "Price has no yield within the supported domain")
    for n in range(1, 101):
        mid = (lo + hi) / 2; fm = g(mid)
        if fm == 0 or hi - lo <= 1e-12:
            if abs(fm) <= 1e-9: return mid, n, fm
            raise BondError("SOLVER_NON_CONVERGENCE", "Yield residual exceeds tolerance")
        if fm > 0: lo = mid
        else: hi = mid
    raise BondError("SOLVER_NON_CONVERGENCE", "Yield solver reached its iteration limit")

def price(req: Request) -> dict:
    i = req.instrument; dates = _schedule(req); s = req.settlement_date
    period_index = max(k for k, d in enumerate(dates[:-1]) if d <= s)
    period_days = (dates[period_index + 1] - dates[period_index]).days
    fraction = (s - dates[period_index]).days / period_days
    coupon = i.face_value * i.coupon_rate / i.coupon_frequency
    if not math.isfinite(coupon): raise BondError("NUMERICAL_OVERFLOW", "Coupon amount overflowed")
    flows = [(k, d, coupon + (i.redemption_amount if d == i.maturity_date else 0.0)) for k, d in enumerate(dates[1:], 1) if d > s]
    if not flows: raise BondError("INVALID_SETTLEMENT", "No buyer-owned cash flows remain")
    exponents = [k - period_index - fraction for k, _, _ in flows]
    amounts = [amount for _, _, amount in flows]
    accrued = coupon * fraction
    target = req.market_value * i.face_value / 100
    if req.market_kind == "price" and req.price_type == "CLEAN": target += accrued
    if req.market_kind == "price": y, iterations, residual = _solve(target, amounts, exponents, req.compounding_frequency)
    else: y = req.market_value; iterations = residual = None
    dirty, pvs = _evaluate(amounts, exponents, y, req.compounding_frequency)
    dirty_per_100 = dirty / i.face_value * 100; accrued_per_100 = accrued / i.face_value * 100; clean_per_100 = dirty_per_100 - accrued_per_100
    m = req.compounding_frequency
    macaulay = fsum((w / m) * pv for w, pv in zip(exponents, pvs)) / dirty
    modified = macaulay / (1 + y / m)
    convexity = fsum(pv * w * (w + 1) for w, pv in zip(exponents, pvs)) / (m*m*(1+y/m)**2*dirty)
    dv01 = modified * dirty * 0.0001
    values = (clean_per_100 * i.face_value / 100, dirty, accrued, clean_per_100, dirty_per_100, y, macaulay, modified, convexity, dv01, dv01 / i.face_value * 100)
    if not all(math.isfinite(v) for v in values): raise BondError("NUMERICAL_OVERFLOW", "Pricing produced a non-finite result")
    def rounded(v, places):
        with localcontext() as ctx:
            ctx.prec = 400
            quantum = Decimal(1).scaleb(-places)
            return float(Decimal(str(v)).quantize(quantum, rounding=ROUND_HALF_EVEN))
    result = {"instrument_id": i.instrument_id, "settlement_date": s.isoformat(), "market_snapshot_id": req.snapshot_id, "pricing_method": "YIELD", "clean_price": rounded(rounded(dirty, 2) - rounded(accrued, 2), 2), "dirty_price": rounded(dirty, 2), "accrued_interest": rounded(accrued, 2), "clean_price_per_100": rounded(clean_per_100, 10), "dirty_price_per_100": rounded(dirty_per_100, 10), "yield_to_maturity": rounded(y, 12), "macaulay_duration": rounded(macaulay, 10), "modified_duration": rounded(modified, 10), "convexity": rounded(convexity, 10), "dv01": rounded(dv01, 10), "dv01_per_100": rounded(dv01 / i.face_value * 100, 10), "remaining_cash_flows": len(flows), "conventions_used": {"day_count_convention": i.day_count_convention, "business_day_convention": i.business_day_convention, "yield_basis": req.yield_basis, "compounding_frequency": req.compounding_frequency, "defaults_applied": list(req.defaults_applied)}}
    if req.market_kind == "price": result["solver"] = {"yield": y, "iterations": iterations, "residual": residual, "solver_method": "BISECTION"}
    if req.trace: result["pricing_trace"] = [{"contractual_date": d.isoformat(), "amount": amount, "discount_time": w} for (_, d, amount), w in zip(flows, exponents)]
    return result

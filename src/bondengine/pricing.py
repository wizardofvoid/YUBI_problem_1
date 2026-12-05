import calendar, math
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from datetime import date
from math import fsum
from .errors import BondError
from .models import Request
from .daycount import year_fraction
from .calendar import Calendar, adjust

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
    if dates[0] != i.accrual_start_date: raise BondError("INVALID_INSTRUMENT", "Regular schedule must start at accrual start")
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
    if abs(flo) <= 1e-9: return lo, 0, flo
    if abs(fhi) <= 1e-9: return hi, 0, fhi
    if flo < 0 or fhi > 0: raise BondError("INVALID_YIELD_DOMAIN", "Price has no yield within the supported domain")
    a, b, c = lo, hi, lo
    fa, fb, fc = flo, fhi, flo
    d = e = b - a
    for n in range(1, 101):
        if fb * fc > 0:
            c, fc = a, fa
            d = e = b - a
        if abs(fc) < abs(fb):
            a, b, c = b, c, b
            fa, fb, fc = fb, fc, fb
        half_width = (c - b) / 2
        if fb == 0 or abs(c - b) <= 1e-12:
            if abs(fb) <= 1e-9: return b, n, fb
            raise BondError("SOLVER_NON_CONVERGENCE", "Yield residual exceeds tolerance")
        tolerance = 2 * math.ulp(b) + 1e-15
        if abs(e) >= tolerance and abs(fa) > abs(fb):
            s = fb / fa
            if a == c:
                p, q = 2 * half_width * s, 1 - s
            else:
                q, r = fa / fc, fb / fc
                p = s * (2 * half_width * q * (q - r) - (b - a) * (r - 1))
                q = (q - 1) * (r - 1) * (s - 1)
            if p > 0: q = -q
            p = abs(p)
            if q != 0 and 2 * p < min(3 * half_width * q - abs(tolerance * q), abs(e * q)):
                e, d = d, p / q
            else:
                d = e = half_width
        else:
            d = e = half_width
        a, fa = b, fb
        b += d if abs(d) > tolerance else math.copysign(tolerance, half_width)
        fb = g(b)
    raise BondError("SOLVER_NON_CONVERGENCE", "Yield solver reached its iteration limit")

def price(req: Request, calendar: Calendar | None = None) -> dict:
    i = req.instrument; dates = _schedule(req); s = req.settlement_date
    payment_dates = {d: adjust(d, i.business_day_convention, calendar) for d in dates[1:]}
    period_index = max(k for k, d in enumerate(dates[:-1]) if d <= s)
    def alpha(a, b):
        return year_fraction(a, b, i.day_count_convention, grid=dates,
                             frequency=i.coupon_frequency, end_of_month=i.end_of_month)
    period_alpha = alpha(dates[period_index], dates[period_index + 1])
    if period_alpha <= 0:
        raise BondError("INVALID_INSTRUMENT", "Accrual period has zero year fraction")
    fraction = alpha(dates[period_index], s) / period_alpha
    coupon_unit = i.face_value * i.coupon_rate
    if not math.isfinite(coupon_unit): raise BondError("NUMERICAL_OVERFLOW", "Coupon amount overflowed")
    accrued = (coupon_unit * alpha(dates[period_index], s)
               if i.coupon_amount_method == "ACCRUAL"
               else coupon_unit / i.coupon_frequency * fraction)
    flows = []
    for k, d in enumerate(dates[1:], 1):
        if d <= s:
            continue
        payment = payment_dates[d]
        if payment <= s:
            raise BondError("INVALID_SETTLEMENT", "Buyer-owned payment is on or before settlement")
        coupon = (coupon_unit * alpha(dates[k - 1], d)
                  if i.coupon_amount_method == "ACCRUAL"
                  else coupon_unit / i.coupon_frequency)
        flows.append((k, d, payment, coupon + (i.redemption_amount if d == i.maturity_date else 0.0)))
    if not flows: raise BondError("INVALID_SETTLEMENT", "No buyer-owned cash flows remain")
    exponents = ([req.compounding_frequency * alpha(s, d) for _, d, _, _ in flows]
                 if req.yield_basis == "DAY_COUNT"
                 else [k - period_index - fraction for k, _, _, _ in flows])
    if any(w < 0 for w in exponents) or any(b < a for a, b in zip(exponents, exponents[1:])):
        raise BondError("INVALID_INSTRUMENT", "Discount times must be nonnegative and ordered")
    amounts = [amount for _, _, _, amount in flows]
    if not all(math.isfinite(v) for v in (*amounts, accrued, *exponents)):
        raise BondError("NUMERICAL_OVERFLOW", "Cash flow or discount time overflowed")
    target = req.market_value * i.face_value / 100
    if req.market_kind == "price" and req.price_type == "CLEAN": target += accrued
    if req.market_kind == "price": y, iterations, residual = _solve(target, amounts, exponents, req.compounding_frequency)
    else: y = req.market_value; iterations = residual = None
    dirty, pvs = _evaluate(amounts, exponents, y, req.compounding_frequency)
    if dirty <= 0 or not math.isfinite(dirty):
        raise BondError("NUMERICAL_OVERFLOW", "Present value is not representable")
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
            return float(Decimal(v).quantize(quantum, rounding=ROUND_HALF_EVEN))
    result = {"instrument_id": i.instrument_id, "settlement_date": s.isoformat(), "market_snapshot_id": req.snapshot_id, "pricing_method": "YIELD", "clean_price": rounded(rounded(dirty, 2) - rounded(accrued, 2), 2), "dirty_price": rounded(dirty, 2), "accrued_interest": rounded(accrued, 2), "clean_price_per_100": rounded(clean_per_100, 10), "dirty_price_per_100": rounded(dirty_per_100, 10), "yield_to_maturity": rounded(y, 12), "macaulay_duration": rounded(macaulay, 10), "modified_duration": rounded(modified, 10), "convexity": rounded(convexity, 10), "dv01": rounded(dv01, 10), "dv01_per_100": rounded(dv01 / i.face_value * 100, 10), "remaining_cash_flows": len(flows), "conventions_used": {"day_count_convention": i.day_count_convention, "business_day_convention": i.business_day_convention, "coupon_amount_method": i.coupon_amount_method, "yield_basis": req.yield_basis, "compounding_frequency": req.compounding_frequency, "defaults_applied": list(req.defaults_applied)}}
    if calendar is not None:
        result["conventions_used"].update({"calendar_id": calendar.id,
                                           "calendar_version": calendar.version,
                                           "calendar_digest": calendar.digest})
    if req.market_kind == "price": result["solver"] = {"yield": y, "iterations": iterations, "residual": residual, "solver_method": "BRENT"}
    if req.trace: result["pricing_trace"] = [{"contractual_date": d.isoformat(), "payment_date": payment.isoformat(), "amount": amount, "discount_time": w, "present_value": pv} for (_, d, payment, amount), w, pv in zip(flows, exponents, pvs)]
    return result

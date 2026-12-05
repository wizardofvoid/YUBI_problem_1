import calendar, math
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from datetime import date
from math import fsum
from .errors import BondError
from .models import Instrument, Request
from .daycount import year_fraction
from .calendar import Calendar, adjust
from .curve_pricing import evaluate_curve
from .cache import ContractCache

def add_months(anchor: date, months: int, eom: bool = False) -> date:
    index = anchor.year * 12 + anchor.month - 1 + months
    year, month0 = divmod(index, 12); month = month0 + 1
    if not 1 <= year <= 9999:
        raise BondError("INVALID_INSTRUMENT", "Reference grid exceeds supported date range")
    last = calendar.monthrange(year, month)[1]
    month_end_anchor = anchor.day == calendar.monthrange(anchor.year, anchor.month)[1]
    return date(year, month, last if eom and month_end_anchor else min(anchor.day, last))

def _reference_grid(req: Request) -> list[date]:
    i = req.instrument
    step = 12 // (i.coupon_frequency or req.compounding_frequency)
    anchor = i.penultimate_coupon_date or i.maturity_date
    backward = [anchor]
    n = 1
    while backward[-1] > i.accrual_start_date:
        backward.append(add_months(anchor, -step * n, i.end_of_month))
        n += 1
        if len(backward) > 1202: raise BondError("INVALID_INSTRUMENT", "Reference grid exceeds supported bound")
    forward = [anchor]
    n = 1
    while forward[-1] < i.maturity_date:
        forward.append(add_months(anchor, step * n, i.end_of_month))
        n += 1
        if len(backward) + len(forward) - 1 > 1202:
            raise BondError("INVALID_INSTRUMENT", "Reference grid exceeds supported bound")
    return backward[::-1] + forward[1:]


def _schedule(req: Request, grid: list[date] | None = None) -> list[date]:
    i = req.instrument
    if i.instrument_type == "ZERO_COUPON":
        return [i.accrual_start_date, i.maturity_date]
    grid = grid if grid is not None else _reference_grid(req)
    anchor = i.penultimate_coupon_date or i.maturity_date
    if i.first_coupon_date is not None and i.first_coupon_date not in grid:
        raise BondError("INVALID_INSTRUMENT", "First coupon date is off the reference grid")
    dates = [i.accrual_start_date]
    dates.extend(d for d in grid if i.accrual_start_date < d <= anchor
                 and (i.first_coupon_date is None or d >= i.first_coupon_date))
    if anchor != i.maturity_date:
        dates.append(i.maturity_date)
    if len(dates) - 1 > 1201:
        raise BondError("INVALID_INSTRUMENT", "Schedule exceeds supported flow bound")
    return dates


@dataclass(frozen=True, slots=True)
class Contract:
    grid: tuple[date, ...]
    dates: tuple[date, ...]
    coupons: tuple[float, ...]


def _alpha(i: Instrument, grid, frequency: int, a: date, b: date) -> float:
    return year_fraction(a, b, i.day_count_convention, grid=grid,
                         frequency=frequency, end_of_month=i.end_of_month)


def _phi(i: Instrument, grid, frequency: int, a: date, b: date) -> float:
    if a == b:
        return 0.0
    terms = []
    for k in range(bisect_right(grid, a) - 1, bisect_left(grid, b)):
        left, right = grid[k], grid[k + 1]
        denominator = _alpha(i, grid, frequency, left, right)
        if denominator <= 0:
            raise BondError("INVALID_INSTRUMENT", "Reference period has zero year fraction")
        terms.append(_alpha(i, grid, frequency, max(a, left), min(b, right)) / denominator)
    return fsum(terms)


def _build_contract(req: Request) -> Contract:
    i = req.instrument
    frequency = i.coupon_frequency or req.compounding_frequency
    grid = tuple(_reference_grid(req))
    dates = tuple(_schedule(req, grid))
    coupon_unit = i.face_value * i.coupon_rate
    if not math.isfinite(coupon_unit):
        raise BondError("NUMERICAL_OVERFLOW", "Coupon amount overflowed")
    coupons = []
    for start, end in zip(dates, dates[1:]):
        if i.instrument_type == "ZERO_COUPON":
            coupon = 0.0
        elif i.coupon_amount_method == "ACCRUAL":
            coupon = coupon_unit * _alpha(i, grid, frequency, start, end)
        else:
            coupon = coupon_unit / frequency * _phi(i, grid, frequency, start, end)
        if not math.isfinite(coupon):
            raise BondError("NUMERICAL_OVERFLOW", "Coupon amount overflowed")
        coupons.append(coupon)
    return Contract(grid, dates, tuple(coupons))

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

def price(req: Request, calendar: Calendar | None = None,
          cache: ContractCache | None = None) -> dict:
    i = req.instrument; s = req.settlement_date
    if (calendar.id if calendar is not None else None) != i.holiday_calendar_id:
        raise BondError("CALENDAR_ERROR", "Calendar does not match requested ID", "holiday_calendar_id")
    frequency = i.coupon_frequency or req.compounding_frequency
    key = (i, i.face_value.hex(), i.redemption_amount.hex(), i.coupon_rate.hex(),
           frequency, calendar.digest if calendar is not None else None)
    contract = (cache.get_or_build(key, lambda: _build_contract(req))
                if cache is not None else _build_contract(req))
    grid, dates = contract.grid, contract.dates
    period_index = max(k for k, d in enumerate(dates[:-1]) if d <= s)
    def alpha(a, b):
        return _alpha(i, grid, frequency, a, b)
    def phi(a, b):
        return _phi(i, grid, frequency, a, b)
    def tau(d):
        k = bisect_right(grid, d) - 1
        if d == grid[k]: return float(k)
        denominator = alpha(grid[k], grid[k + 1])
        if denominator <= 0:
            raise BondError("INVALID_INSTRUMENT", "Reference period has zero year fraction")
        return k + alpha(grid[k], d) / denominator
    coupon_unit = i.face_value * i.coupon_rate
    if i.instrument_type == "ZERO_COUPON":
        accrued = 0.0
    elif i.coupon_amount_method == "ACCRUAL":
        accrued = coupon_unit * alpha(dates[period_index], s)
    else:
        accrued = coupon_unit / frequency * phi(dates[period_index], s)
    flows = []
    for k, d in enumerate(dates[1:], 1):
        if d <= s:
            continue
        payment = adjust(d, i.business_day_convention, calendar)
        if payment <= s:
            raise BondError("INVALID_SETTLEMENT", "Buyer-owned payment is on or before settlement")
        start = dates[k - 1]
        coupon = contract.coupons[k - 1]
        principal = i.redemption_amount if d == i.maturity_date else 0.0
        flows.append((start, d, payment, coupon, principal))
    if not flows: raise BondError("INVALID_SETTLEMENT", "No buyer-owned cash flows remain")
    amounts = [coupon + principal for _, _, _, coupon, principal in flows]
    if not all(math.isfinite(v) for v in (*amounts, accrued)):
        raise BondError("NUMERICAL_OVERFLOW", "Cash flow overflowed")
    if req.market_kind == "curve":
        if req.curve is None: raise BondError("INVALID_MARKET_DATA", "Missing discount curve")
        dirty, discount_factors, pvs = evaluate_curve(
            [(payment, amount) for (_, _, payment, _, _), amount in zip(flows, amounts)],
            req.curve, s)
        exponents = None
        y = iterations = residual = None
    else:
        if req.yield_basis == "DAY_COUNT":
            exponents = [req.compounding_frequency * alpha(s, d) for _, d, _, _, _ in flows]
        else:
            settlement_tau = tau(s)
            exponents = [tau(d) - settlement_tau for _, d, _, _, _ in flows]
        if (any(w < 0 for w in exponents)
                or any(b < a for a, b in zip(exponents, exponents[1:]))):
            raise BondError("INVALID_INSTRUMENT", "Discount times must be nonnegative and ordered")
        if not all(math.isfinite(w) for w in exponents):
            raise BondError("NUMERICAL_OVERFLOW", "Discount time overflowed")
        target = req.market_value * i.face_value / 100
        if req.market_kind == "price" and req.price_type == "CLEAN": target += accrued
        if req.market_kind == "price":
            y, iterations, residual = _solve(target, amounts, exponents, req.compounding_frequency)
        else:
            y = req.market_value
            iterations = residual = None
        dirty, pvs = _evaluate(amounts, exponents, y, req.compounding_frequency)
    if dirty <= 0 or not math.isfinite(dirty):
        raise BondError("NUMERICAL_OVERFLOW", "Present value is not representable")
    dirty_per_100 = dirty / i.face_value * 100; accrued_per_100 = accrued / i.face_value * 100; clean_per_100 = dirty_per_100 - accrued_per_100
    if req.market_kind == "curve":
        macaulay = modified = convexity = dv01 = None
    else:
        m = req.compounding_frequency
        macaulay = fsum((w / m) * pv for w, pv in zip(exponents, pvs)) / dirty
        modified = macaulay / (1 + y / m)
        convexity = fsum(pv * w * (w + 1) for w, pv in zip(exponents, pvs)) / (m*m*(1+y/m)**2*dirty)
        dv01 = modified * dirty * 0.0001
    values = (clean_per_100 * i.face_value / 100, dirty, accrued, clean_per_100,
              dirty_per_100, y, macaulay, modified, convexity, dv01,
              dv01 / i.face_value * 100 if dv01 is not None else None)
    if not all(math.isfinite(v) for v in values if v is not None):
        raise BondError("NUMERICAL_OVERFLOW", "Pricing produced a non-finite result")
    def rounded(v, places):
        with localcontext() as ctx:
            ctx.prec = 400
            quantum = Decimal(1).scaleb(-places)
            return float(Decimal(v).quantize(quantum, rounding=ROUND_HALF_EVEN))
    def rounded_or_none(v, places):
        return rounded(v, places) if v is not None else None
    result = {
        "instrument_id": i.instrument_id,
        "settlement_date": s.isoformat(),
        "market_snapshot_id": req.snapshot_id,
        "pricing_method": "CURVE" if req.market_kind == "curve" else "YIELD",
        "clean_price": rounded(rounded(dirty, 2) - rounded(accrued, 2), 2),
        "dirty_price": rounded(dirty, 2),
        "accrued_interest": rounded(accrued, 2),
        "clean_price_per_100": rounded(clean_per_100, 10),
        "dirty_price_per_100": rounded(dirty_per_100, 10),
        "yield_to_maturity": rounded_or_none(y, 12),
        "macaulay_duration": rounded_or_none(macaulay, 10),
        "modified_duration": rounded_or_none(modified, 10),
        "convexity": rounded_or_none(convexity, 10),
        "dv01": rounded_or_none(dv01, 10),
        "dv01_per_100": rounded_or_none(dv01 / i.face_value * 100 if dv01 is not None else None, 10),
        "remaining_cash_flows": len(flows),
        "conventions_used": {
            "day_count_convention": i.day_count_convention,
            "business_day_convention": i.business_day_convention,
            "coupon_amount_method": i.coupon_amount_method,
            "yield_basis": req.yield_basis,
            "compounding_frequency": req.compounding_frequency,
            "defaults_applied": list(req.defaults_applied),
        },
    }
    if calendar is not None:
        result["conventions_used"].update({"calendar_id": calendar.id,
                                           "calendar_version": calendar.version,
                                           "calendar_digest": calendar.digest})
    if req.market_kind == "price": result["solver"] = {"yield": y, "iterations": iterations, "residual": residual, "solver_method": "BRENT"}
    if req.trace:
        result["pricing_trace"] = [
            {"accrual_start": start.isoformat(), "accrual_end": d.isoformat(),
             "contractual_date": d.isoformat(), "payment_date": payment.isoformat(),
             "coupon_amount": coupon, "principal_amount": principal,
             "amount": coupon + principal,
             "discount_factor" if req.market_kind == "curve" else "discount_time": discount,
             "present_value": pv}
            for (start, d, payment, coupon, principal), discount, pv in zip(
                flows, discount_factors if req.market_kind == "curve" else exponents, pvs)]
    return result

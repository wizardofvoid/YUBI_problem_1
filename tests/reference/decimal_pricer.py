from datetime import date
from decimal import Decimal, localcontext
import calendar

def _add_months(anchor, months):
    index = anchor.year * 12 + anchor.month - 1 + months
    year, month0 = divmod(index, 12); month = month0 + 1
    return date(year, month, min(anchor.day, calendar.monthrange(year, month)[1]))

def regular_price(face, coupon_rate, frequency, issue, maturity, settlement, yield_rate):
    """Standalone Decimal oracle for regular ACT/365F period-basis bonds."""
    step = 12 // frequency
    dates = [maturity]; n = 1
    while dates[-1] > issue:
        dates.append(_add_months(maturity, -step * n)); n += 1
    dates.reverse()
    period = max(k for k, d in enumerate(dates[:-1]) if d <= settlement)
    fraction = Decimal((settlement - dates[period]).days) / Decimal((dates[period + 1] - dates[period]).days)
    coupon = Decimal(str(face)) * Decimal(str(coupon_rate)) / Decimal(frequency)
    y = Decimal(str(yield_rate)); base = Decimal(1) + y / Decimal(frequency)
    with localcontext() as ctx:
        ctx.prec = 80
        dirty = Decimal(0)
        for k, d in enumerate(dates[1:], 1):
            if d > settlement:
                amount = coupon + (Decimal(str(face)) if d == maturity else Decimal(0))
                dirty += amount / (base ** (Decimal(k - period) - fraction))
        accrued = coupon * fraction
        return dirty, accrued

"""Log-linear discount-curve interpolation and settlement-relative valuation."""

import math
from bisect import bisect_right
from datetime import date
from math import fsum

from .errors import BondError
from .models import CurveQuote


def evaluate_curve(flows: list[tuple[date, float]], curve: CurveQuote,
                   settlement: date) -> tuple[float, tuple[float, ...], tuple[float, ...]]:
    dates = (curve.curve_date,) + tuple(day for day, _ in curve.nodes)
    times = tuple((day - curve.curve_date).days / 365 for day in dates)
    logs = (0.0,) + tuple(math.log(factor) for _, factor in curve.nodes)

    def log_discount(day: date) -> float:
        if day < dates[0] or day > dates[-1]:
            raise BondError("INVALID_MARKET_DATA", "Date is outside discount curve coverage",
                            "market.discount_curve")
        index = bisect_right(dates, day) - 1
        if index == len(dates) - 1:
            return logs[index]
        elapsed = (day - curve.curve_date).days / 365
        weight = (elapsed - times[index]) / (times[index + 1] - times[index])
        return logs[index] + weight * (logs[index + 1] - logs[index])

    settlement_log = log_discount(settlement)
    try:
        factors = tuple(math.exp(log_discount(payment) - settlement_log)
                        for payment, _ in flows)
        if any(factor == 0.0 for factor in factors):
            raise BondError("NUMERICAL_OVERFLOW", "Curve discount factor underflowed")
        pvs = tuple(amount * factor for (_, amount), factor in zip(flows, factors))
        dirty = fsum(pvs)
    except OverflowError as exc:
        raise BondError("NUMERICAL_OVERFLOW", "Curve valuation overflowed") from exc
    if not math.isfinite(dirty) or not all(math.isfinite(v) for v in (*factors, *pvs)):
        raise BondError("NUMERICAL_OVERFLOW", "Curve valuation overflowed")
    return dirty, factors, pvs

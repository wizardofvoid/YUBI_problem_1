"""Contractual year fractions for the supported bond conventions."""

import calendar
from datetime import date
from collections.abc import Sequence

from .errors import BondError


CONVENTIONS = frozenset({
    "ACT_360", "ACT_365_FIXED", "THIRTY_360_US", "THIRTY_E_360",
    "ACT_ACT_ISDA", "ACT_ACT_ICMA",
})


def _last_february_day(day: date) -> bool:
    return day.month == 2 and day.day == calendar.monthrange(day.year, 2)[1]


def year_fraction(a: date, b: date, convention: str, *,
                  grid: Sequence[date] | None = None,
                  frequency: int | None = None,
                  end_of_month: bool = False) -> float:
    if a > b:
        raise BondError("INVALID_INSTRUMENT", "Day-count interval runs backwards")
    if a == b:
        return 0.0
    days = (b - a).days
    if convention == "ACT_360":
        return days / 360
    if convention == "ACT_365_FIXED":
        return days / 365
    if convention == "THIRTY_360_US":
        d1, d2 = a.day, b.day
        if end_of_month and _last_february_day(a):
            if _last_february_day(b):
                d2 = 30
            d1 = 30
        if d2 == 31 and d1 >= 30:
            d2 = 30
        if d1 == 31:
            d1 = 30
        return (360 * (b.year - a.year) + 30 * (b.month - a.month) + d2 - d1) / 360
    if convention == "THIRTY_E_360":
        return (360 * (b.year - a.year) + 30 * (b.month - a.month)
                + min(b.day, 30) - min(a.day, 30)) / 360
    if convention == "ACT_ACT_ISDA":
        total = 0.0
        current = a
        while current < b:
            end = min(b, date(current.year + 1, 1, 1)) if current.year < 9999 else b
            total += (end - current).days / (366 if calendar.isleap(current.year) else 365)
            current = end
        return total
    if convention == "ACT_ACT_ICMA":
        if grid is None or frequency not in (1, 2, 4, 12):
            raise BondError("INVALID_INSTRUMENT", "ICMA requires a reference grid and frequency")
        if a < grid[0] or b > grid[-1]:
            raise BondError("INVALID_INSTRUMENT", "ICMA interval is outside the reference grid")
        return sum((min(b, right) - max(a, left)).days /
                   (frequency * (right - left).days)
                   for left, right in zip(grid, grid[1:])
                   if a < right and b > left)
    raise BondError("UNSUPPORTED_CONVENTION", "Unknown day-count convention", "day_count_convention")

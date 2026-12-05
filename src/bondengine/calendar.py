"""Versioned illustrative calendars and payment-date adjustment."""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .errors import BondError


RULES = frozenset({"UNADJUSTED", "FOLLOWING", "MODIFIED_FOLLOWING",
                   "PRECEDING", "MODIFIED_PRECEDING"})
CALENDAR_IDS = frozenset({"WEEKENDS_ONLY", "SAMPLE_IN"})
CALENDAR_DIR = Path(__file__).resolve().parents[2] / "data" / "calendars"


@dataclass(frozen=True, slots=True)
class Calendar:
    id: str
    version: str
    digest: str
    weekend: frozenset[int]
    holidays: frozenset[date]
    start: date
    end: date

    def is_business_day(self, day: date) -> bool:
        if not self.start <= day <= self.end:
            raise BondError("CALENDAR_ERROR", "Date is outside calendar coverage")
        return day.weekday() not in self.weekend and day not in self.holidays


def load_calendar(calendar_id: str) -> Calendar:
    if not isinstance(calendar_id, str) or calendar_id not in CALENDAR_IDS:
        raise BondError("CALENDAR_ERROR", "Unknown calendar", "holiday_calendar_id")
    try:
        data = json.loads((CALENDAR_DIR / f"{calendar_id}.json").read_text(encoding="utf-8"))
        start, end = date.fromisoformat(data["coverage_start"]), date.fromisoformat(data["coverage_end"])
        holidays = frozenset(date.fromisoformat(day) for day in data["holidays"])
        weekend = frozenset(data["weekend_days"])
        if (data["id"] != calendar_id or not isinstance(data["version"], str)
                or not data["version"] or start > end
                or not weekend or any(type(day) is not int or day not in range(7) for day in weekend)
                or any(not start <= day <= end for day in holidays)):
            raise ValueError("Invalid calendar content")
        canonical = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return Calendar(calendar_id, data["version"], hashlib.sha256(canonical).hexdigest(),
                        weekend, holidays, start, end)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise BondError("CALENDAR_ERROR", "Calendar data is missing or invalid", "holiday_calendar_id") from exc


def adjust(day: date, rule: str, calendar: Calendar | None) -> date:
    if rule == "UNADJUSTED":
        return day
    if rule not in RULES or calendar is None:
        raise BondError("CALENDAR_ERROR", "Adjustment requires a supported rule and calendar")
    if calendar.is_business_day(day):
        return day

    def seek(direction: int) -> date:
        current = day
        while True:
            try:
                current += timedelta(days=direction)
            except OverflowError as exc:
                raise BondError("CALENDAR_ERROR", "Adjustment exceeds supported date range") from exc
            if calendar.is_business_day(current):
                return current

    if rule in ("FOLLOWING", "MODIFIED_FOLLOWING"):
        following = seek(1)
        return seek(-1) if rule == "MODIFIED_FOLLOWING" and following.month != day.month else following
    preceding = seek(-1)
    return seek(1) if rule == "MODIFIED_PRECEDING" and preceding.month != day.month else preceding

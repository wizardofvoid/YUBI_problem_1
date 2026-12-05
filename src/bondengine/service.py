import json
from pathlib import Path

from .parsing import parse_request
from .pricing import price
from .calendar import CALENDAR_IDS, Calendar, validate_calendar
from .errors import BondError


CALENDAR_DIR = Path(__file__).resolve().parents[2] / "data" / "calendars"


def load_calendar(calendar_id: str) -> Calendar:
    if not isinstance(calendar_id, str) or calendar_id not in CALENDAR_IDS:
        raise BondError("CALENDAR_ERROR", "Unknown calendar", "holiday_calendar_id")
    try:
        data = json.loads((CALENDAR_DIR / f"{calendar_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BondError("CALENDAR_ERROR", "Calendar data is missing or invalid", "holiday_calendar_id") from exc
    return validate_calendar(calendar_id, data)

def value(raw: dict) -> dict:
    request = parse_request(raw)
    calendar = (load_calendar(request.instrument.holiday_calendar_id)
                if request.instrument.holiday_calendar_id else None)
    return price(request, calendar)

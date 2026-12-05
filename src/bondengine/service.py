import json
from pathlib import Path

from .parsing import parse_request
from .pricing import price
from .calendar import CALENDAR_IDS, Calendar, validate_calendar
from .errors import BondError
from .cache import ContractCache


CALENDAR_DIR = Path(__file__).resolve().parents[2] / "data" / "calendars"
DEFAULT_CACHE = ContractCache()


def load_calendar(calendar_id: str) -> Calendar:
    if not isinstance(calendar_id, str) or calendar_id not in CALENDAR_IDS:
        raise BondError("CALENDAR_ERROR", "Unknown calendar", "holiday_calendar_id")
    try:
        data = json.loads((CALENDAR_DIR / f"{calendar_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BondError("CALENDAR_ERROR", "Calendar data is missing or invalid", "holiday_calendar_id") from exc
    return validate_calendar(calendar_id, data)

def value(raw: dict, cache: ContractCache | None = DEFAULT_CACHE,
          calendars: dict[str, Calendar] | None = None) -> dict:
    request = parse_request(raw)
    calendar_id = request.instrument.holiday_calendar_id
    if calendar_id and calendars is not None and calendar_id not in calendars:
        calendars[calendar_id] = load_calendar(calendar_id)
    calendar = (calendars[calendar_id] if calendars is not None else load_calendar(calendar_id)) if calendar_id else None
    return price(request, calendar, cache)

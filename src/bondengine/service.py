from .parsing import parse_request
from .pricing import price
from .calendar import load_calendar

def value(raw: dict) -> dict:
    request = parse_request(raw)
    calendar = (load_calendar(request.instrument.holiday_calendar_id)
                if request.instrument.holiday_calendar_id else None)
    return price(request, calendar)

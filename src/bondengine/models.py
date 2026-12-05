from dataclasses import dataclass
from datetime import date

@dataclass(frozen=True, slots=True)
class Instrument:
    instrument_id: str
    instrument_type: str
    currency: str
    face_value: float
    redemption_amount: float
    coupon_rate: float
    coupon_frequency: int | None
    issue_date: date
    accrual_start_date: date
    maturity_date: date
    day_count_convention: str
    business_day_convention: str
    end_of_month: bool
    coupon_amount_method: str
    holiday_calendar_id: str | None
    first_coupon_date: date | None
    penultimate_coupon_date: date | None


@dataclass(frozen=True, slots=True)
class CurveQuote:
    curve_date: date
    nodes: tuple[tuple[date, float], ...]


@dataclass(frozen=True, slots=True)
class Request:
    instrument: Instrument
    settlement_date: date
    snapshot_id: str
    market_kind: str
    market_value: float | None
    price_type: str | None
    yield_basis: str | None
    compounding_frequency: int | None
    trace: bool
    defaults_applied: tuple[str, ...]
    curve: CurveQuote | None = None

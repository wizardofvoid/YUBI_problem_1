import json, math
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any
from .errors import BondError
from .models import CurveQuote, Instrument, Request
from .daycount import CONVENTIONS
from .calendar import RULES, CALENDAR_IDS

def _date(value: Any, field: str) -> date:
    try: return date.fromisoformat(value)
    except (TypeError, ValueError): raise BondError("INVALID_REQUEST", "Expected ISO date", field)

def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise BondError("INVALID_REQUEST", "Expected a finite number", field)
    try: result = float(value)
    except (OverflowError, ValueError): raise BondError("INVALID_REQUEST", "Expected a finite number", field)
    if not math.isfinite(result): raise BondError("INVALID_REQUEST", "Expected a finite number", field)
    return result

def _object(value: Any, field: str) -> dict:
    if not isinstance(value, dict): raise BondError("INVALID_REQUEST", "Expected an object", field)
    return value

def _reject_unknown(value: dict, allowed: set[str], field: str) -> None:
    unknown = set(value) - allowed
    if unknown: raise BondError("INVALID_REQUEST", f"Unknown field: {field}.{sorted(unknown)[0]}", field)

def parse_request(raw: dict) -> Request:
    if not isinstance(raw, dict): raise BondError("INVALID_REQUEST", "Request must be an object")
    if "instrument" not in raw:
        raise BondError("INVALID_REQUEST", "Missing required instrument object", "instrument")
    _reject_unknown(raw, {"instrument", "settlement_date", "market", "yield_basis", "compounding_frequency", "trace"}, "request")
    inst_raw = _object(raw.get("instrument"), "instrument")
    allowed_i = {"instrument_id", "instrument_type", "currency", "face_value", "redemption_amount", "coupon_rate", "coupon_frequency", "issue_date", "accrual_start_date", "first_coupon_date", "penultimate_coupon_date", "maturity_date", "day_count_convention", "business_day_convention", "holiday_calendar_id", "end_of_month", "coupon_amount_method"}
    _reject_unknown(inst_raw, allowed_i, "instrument")
    required_i = {"instrument_id", "instrument_type", "currency", "face_value", "issue_date", "maturity_date", "day_count_convention"}
    typ = inst_raw.get("instrument_type")
    if typ not in ("FIXED_RATE", "ZERO_COUPON"):
        raise BondError("UNSUPPORTED_INSTRUMENT", "Unknown instrument type", "instrument_type")
    if typ == "FIXED_RATE": required_i.update({"coupon_rate", "coupon_frequency"})
    missing = required_i - set(inst_raw)
    if missing: raise BondError("INVALID_INSTRUMENT", f"Missing required field: {sorted(missing)[0]}", sorted(missing)[0])
    coupon_method = inst_raw.get("coupon_amount_method", "PERIODIC")
    if coupon_method not in ("PERIODIC", "ACCRUAL"):
        raise BondError("UNSUPPORTED_CONVENTION", "Unknown coupon amount method", "coupon_amount_method")
    currency = inst_raw.get("currency", "INR")
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isupper(): raise BondError("INVALID_INSTRUMENT", "Currency must be a three-letter code", "currency")
    ident = inst_raw.get("instrument_id")
    if not isinstance(ident, str) or not ident: raise BondError("INVALID_INSTRUMENT", "Instrument ID must be non-empty", "instrument_id")
    issue, accrual, maturity = _date(inst_raw.get("issue_date"), "issue_date"), _date(inst_raw.get("accrual_start_date", inst_raw.get("issue_date")), "accrual_start_date"), _date(inst_raw.get("maturity_date"), "maturity_date")
    face = _number(inst_raw.get("face_value"), "face_value"); redemption = _number(inst_raw.get("redemption_amount", face), "redemption_amount"); coupon = _number(inst_raw.get("coupon_rate", 0), "coupon_rate")
    freq = inst_raw.get("coupon_frequency")
    if typ == "FIXED_RATE":
        if type(freq) is not int or freq not in (1, 2, 4, 12): raise BondError("INVALID_INSTRUMENT", "Coupon frequency must be 1, 2, 4 or 12", "coupon_frequency")
    elif coupon != 0 or "coupon_frequency" in inst_raw or "first_coupon_date" in inst_raw or "penultimate_coupon_date" in inst_raw:
        raise BondError("INVALID_INSTRUMENT", "Zero-coupon bonds cannot specify coupons or stub dates")
    first = _date(inst_raw["first_coupon_date"], "first_coupon_date") if "first_coupon_date" in inst_raw else None
    penultimate = _date(inst_raw["penultimate_coupon_date"], "penultimate_coupon_date") if "penultimate_coupon_date" in inst_raw else None
    maturity_month = maturity.year * 12 + maturity.month
    accrual_month = accrual.year * 12 + accrual.month
    span_months = maturity_month - accrual_month
    if face <= 0 or redemption <= 0 or coupon < 0 or not issue <= accrual < maturity or span_months > 1200 or (span_months == 1200 and maturity.day > accrual.day):
        raise BondError("INVALID_INSTRUMENT", "Inconsistent instrument terms")
    if (penultimate is not None and not accrual < penultimate < maturity) or (first is not None and not accrual < first <= (penultimate or maturity)):
        raise BondError("INVALID_INSTRUMENT", "Inconsistent stub dates")
    day_count = inst_raw.get("day_count_convention")
    if not isinstance(day_count, str) or day_count not in CONVENTIONS: raise BondError("UNSUPPORTED_CONVENTION", "Unknown day-count convention", "day_count_convention")
    business_day = inst_raw.get("business_day_convention", "UNADJUSTED")
    if not isinstance(business_day, str) or business_day not in RULES:
        raise BondError("UNSUPPORTED_CONVENTION", "Unknown business-day convention", "business_day_convention")
    calendar_id = inst_raw.get("holiday_calendar_id")
    if business_day != "UNADJUSTED" and calendar_id is None:
        raise BondError("CALENDAR_ERROR", "Adjustment requires holiday_calendar_id", "holiday_calendar_id")
    if calendar_id is not None and (not isinstance(calendar_id, str) or calendar_id not in CALENDAR_IDS):
        raise BondError("CALENDAR_ERROR", "Unknown calendar", "holiday_calendar_id")
    eom = inst_raw.get("end_of_month", False)
    if type(eom) is not bool: raise BondError("INVALID_INSTRUMENT", "end_of_month must be boolean", "end_of_month")
    inst = Instrument(ident, typ, currency, face, redemption, coupon, freq, issue, accrual, maturity, day_count, business_day, eom, coupon_method, calendar_id, first, penultimate)
    settlement = _date(raw.get("settlement_date"), "settlement_date")
    if not accrual <= settlement < maturity: raise BondError("INVALID_SETTLEMENT", "Settlement must be on or after accrual start and before maturity", "settlement_date")
    market = _object(raw.get("market"), "market"); _reject_unknown(market, {"snapshot_id", "currency", "yield", "price", "discount_curve"}, "market")
    if market.get("currency") != currency: raise BondError("INVALID_MARKET_DATA", "Market currency does not match instrument", "market.currency")
    snapshot = market.get("snapshot_id")
    if not isinstance(snapshot, str) or not snapshot: raise BondError("INVALID_MARKET_DATA", "Snapshot ID must be non-empty", "market.snapshot_id")
    curve_mode = "discount_curve" in market
    if sum(field in market for field in ("yield", "price", "discount_curve")) != 1:
        raise BondError("INVALID_MARKET_DATA", "Market must contain exactly one quote", "market")
    if curve_mode:
        if "yield_basis" in raw or (typ == "FIXED_RATE" and "compounding_frequency" in raw):
            raise BondError("INVALID_REQUEST", "Curve pricing does not use yield conventions")
        basis = None
        comp = raw.get("compounding_frequency") if typ == "ZERO_COUPON" else None
    else:
        basis = raw.get("yield_basis", "PERIOD")
        if basis not in ("PERIOD", "DAY_COUNT"):
            raise BondError("UNSUPPORTED_CONVENTION", "Unknown yield basis", "yield_basis")
        comp = raw.get("compounding_frequency", freq)
    if (not curve_mode or typ == "ZERO_COUPON") and (type(comp) is not int or comp not in (1, 2, 4, 12)):
        raise BondError("INVALID_REQUEST", "compounding_frequency must be 1, 2, 4 or 12", "compounding_frequency")
    if basis == "PERIOD" and typ == "FIXED_RATE" and comp != freq: raise BondError("INVALID_REQUEST", "PERIOD basis requires coupon compounding frequency", "compounding_frequency")
    trace = raw.get("trace", False)
    if type(trace) is not bool: raise BondError("INVALID_REQUEST", "trace must be boolean", "trace")
    defaults = tuple(field for field, source in (
        ("redemption_amount", inst_raw),
        ("accrual_start_date", inst_raw),
        ("business_day_convention", inst_raw),
        ("coupon_amount_method", inst_raw),
    ) if field not in source) + (("yield_basis",) if not curve_mode and "yield_basis" not in raw else ()) + (("compounding_frequency",) if not curve_mode and typ == "FIXED_RATE" and "compounding_frequency" not in raw else ()) + (("coupon_rate",) if typ == "ZERO_COUPON" and "coupon_rate" not in inst_raw else ())
    if curve_mode:
        curve_raw = _object(market["discount_curve"], "market.discount_curve")
        _reject_unknown(curve_raw, {"curve_date", "nodes"}, "market.discount_curve")
        try:
            curve_date = date.fromisoformat(curve_raw["curve_date"])
            nodes_raw = curve_raw["nodes"]
            if curve_date > settlement or not isinstance(nodes_raw, list) or not 1 <= len(nodes_raw) <= 10000:
                raise ValueError("Invalid curve date or nodes")
            nodes = []
            previous = curve_date
            for node in nodes_raw:
                if isinstance(node, dict):
                    if set(node) != {"date", "discount_factor"}: raise ValueError("Invalid curve node fields")
                    node_date_raw, factor_raw = node["date"], node["discount_factor"]
                elif isinstance(node, list) and len(node) == 2:
                    node_date_raw, factor_raw = node
                else:
                    raise ValueError("Invalid curve node")
                node_date = date.fromisoformat(node_date_raw)
                factor = _number(factor_raw, "market.discount_curve.nodes")
                if node_date <= previous or factor <= 0: raise ValueError("Curve nodes must increase and have positive factors")
                nodes.append((node_date, factor))
                previous = node_date
        except (KeyError, TypeError, ValueError, BondError) as exc:
            raise BondError("INVALID_MARKET_DATA", "Invalid discount curve", "market.discount_curve") from exc
        return Request(inst, settlement, snapshot, "curve", None, None, basis, comp, trace, defaults,
                       CurveQuote(curve_date, tuple(nodes)))
    if "yield" in market:
        y = _number(market.get("yield"), "market.yield")
        if not -0.5 <= y <= 10: raise BondError("INVALID_YIELD_DOMAIN", "Yield must be between -0.50 and 10.0", "market.yield")
        return Request(inst, settlement, snapshot, "yield", y, None, basis, comp, trace, defaults)
    quote = _object(market.get("price"), "market.price"); _reject_unknown(quote, {"value_per_100", "type"}, "market.price")
    target = _number(quote.get("value_per_100"), "market.price.value_per_100"); kind = quote.get("type", "CLEAN")
    if kind not in ("CLEAN", "DIRTY") or target <= 0: raise BondError("INVALID_MARKET_DATA", "Price must be positive and CLEAN or DIRTY", "market.price")
    return Request(inst, settlement, snapshot, "price", target, kind, basis, comp, trace, defaults)

def parse_json(text: str) -> dict:
    def reject(value): raise BondError("INVALID_REQUEST", f"Invalid JSON constant: {value}")
    def reject_duplicates(pairs):
        result = {}
        for key, value in pairs:
            if key in result: raise BondError("INVALID_REQUEST", f"Duplicate field: {key}", key)
            result[key] = value
        return result
    try: return json.loads(text, parse_float=Decimal, parse_constant=reject, object_pairs_hook=reject_duplicates)
    except BondError: raise
    except (json.JSONDecodeError, InvalidOperation) as exc: raise BondError("INVALID_REQUEST", str(exc))

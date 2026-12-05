import json, math
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any
from .errors import BondError
from .models import Instrument, Request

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
        flat_allowed = {"instrument_id", "instrument_type", "currency", "face_value", "redemption_amount", "coupon_rate", "coupon_frequency", "issue_date", "accrual_start_date", "maturity_date", "day_count_convention", "business_day_convention", "settlement_date", "yield", "snapshot_id", "yield_basis", "compounding_frequency", "trace", "end_of_month", "coupon_amount_method"}
        _reject_unknown(raw, flat_allowed, "request")
        raw = {"instrument": {k: raw[k] for k in (set(raw) & {"instrument_id", "instrument_type", "currency", "face_value", "redemption_amount", "coupon_rate", "coupon_frequency", "issue_date", "accrual_start_date", "maturity_date", "day_count_convention", "business_day_convention", "end_of_month", "coupon_amount_method"})}, "settlement_date": raw.get("settlement_date"), "yield_basis": raw.get("yield_basis", "PERIOD"), "compounding_frequency": raw.get("compounding_frequency"), "trace": raw.get("trace", False), "market": {"snapshot_id": raw.get("snapshot_id", "SAMPLE"), "currency": raw.get("currency"), "yield": raw.get("yield")}}
    _reject_unknown(raw, {"instrument", "settlement_date", "market", "yield_basis", "compounding_frequency", "trace"}, "request")
    inst_raw = _object(raw.get("instrument"), "instrument")
    allowed_i = {"instrument_id", "instrument_type", "currency", "face_value", "redemption_amount", "coupon_rate", "coupon_frequency", "issue_date", "accrual_start_date", "first_coupon_date", "penultimate_coupon_date", "maturity_date", "day_count_convention", "business_day_convention", "holiday_calendar_id", "end_of_month", "coupon_amount_method"}
    _reject_unknown(inst_raw, allowed_i, "instrument")
    required_i = {"instrument_id", "instrument_type", "currency", "face_value", "coupon_rate", "coupon_frequency", "issue_date", "maturity_date", "day_count_convention"}
    missing = required_i - set(inst_raw)
    if missing: raise BondError("INVALID_INSTRUMENT", f"Missing required field: {sorted(missing)[0]}", sorted(missing)[0])
    unsupported = {"first_coupon_date", "penultimate_coupon_date", "holiday_calendar_id"} & set(inst_raw)
    if unsupported: raise BondError("UNSUPPORTED_CONVENTION", f"Phase 1 does not support {sorted(unsupported)[0]}")
    if inst_raw.get("coupon_amount_method", "PERIODIC") != "PERIODIC":
        raise BondError("UNSUPPORTED_CONVENTION", "Phase 1 supports PERIODIC coupons only", "coupon_amount_method")
    typ = inst_raw.get("instrument_type", "FIXED_RATE")
    if typ != "FIXED_RATE": raise BondError("UNSUPPORTED_INSTRUMENT", "Phase 1 supports FIXED_RATE only", "instrument_type")
    currency = inst_raw.get("currency", "INR")
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isupper(): raise BondError("INVALID_INSTRUMENT", "Currency must be a three-letter code", "currency")
    ident = inst_raw.get("instrument_id")
    if not isinstance(ident, str) or not ident: raise BondError("INVALID_INSTRUMENT", "Instrument ID must be non-empty", "instrument_id")
    issue, accrual, maturity = _date(inst_raw.get("issue_date"), "issue_date"), _date(inst_raw.get("accrual_start_date", inst_raw.get("issue_date")), "accrual_start_date"), _date(inst_raw.get("maturity_date"), "maturity_date")
    face = _number(inst_raw.get("face_value"), "face_value"); redemption = _number(inst_raw.get("redemption_amount", face), "redemption_amount"); coupon = _number(inst_raw.get("coupon_rate"), "coupon_rate")
    freq = inst_raw.get("coupon_frequency")
    if type(freq) is not int or freq not in (1, 2, 4, 12): raise BondError("INVALID_INSTRUMENT", "Coupon frequency must be 1, 2, 4 or 12", "coupon_frequency")
    if face <= 0 or redemption <= 0 or coupon < 0 or not issue <= accrual < maturity or (maturity.year * 12 + maturity.month) - (accrual.year * 12 + accrual.month) > 1200: raise BondError("INVALID_INSTRUMENT", "Inconsistent instrument terms")
    if inst_raw.get("day_count_convention") != "ACT_365_FIXED": raise BondError("UNSUPPORTED_CONVENTION", "Phase 1 supports ACT_365_FIXED only", "day_count_convention")
    if inst_raw.get("business_day_convention", "UNADJUSTED") != "UNADJUSTED": raise BondError("UNSUPPORTED_CONVENTION", "Phase 1 supports UNADJUSTED only", "business_day_convention")
    eom = inst_raw.get("end_of_month", False)
    if type(eom) is not bool: raise BondError("INVALID_INSTRUMENT", "end_of_month must be boolean", "end_of_month")
    inst = Instrument(ident, typ, currency, face, redemption, coupon, freq, issue, accrual, maturity, "ACT_365_FIXED", "UNADJUSTED", eom)
    settlement = _date(raw.get("settlement_date"), "settlement_date")
    if not accrual <= settlement < maturity: raise BondError("INVALID_SETTLEMENT", "Settlement must be on or after accrual start and before maturity", "settlement_date")
    market = _object(raw.get("market"), "market"); _reject_unknown(market, {"snapshot_id", "currency", "yield", "price"}, "market")
    if market.get("currency") != currency: raise BondError("INVALID_MARKET_DATA", "Market currency does not match instrument", "market.currency")
    snapshot = market.get("snapshot_id")
    if not isinstance(snapshot, str) or not snapshot: raise BondError("INVALID_MARKET_DATA", "Snapshot ID must be non-empty", "market.snapshot_id")
    basis = raw.get("yield_basis", "PERIOD")
    if basis != "PERIOD": raise BondError("UNSUPPORTED_CONVENTION", "Phase 1 supports PERIOD yield basis only", "yield_basis")
    comp = raw.get("compounding_frequency", freq)
    if comp is None: comp = freq
    if type(comp) is not int or comp not in (1, 2, 4, 12): raise BondError("INVALID_REQUEST", "compounding_frequency must be 1, 2, 4 or 12", "compounding_frequency")
    if comp != freq: raise BondError("INVALID_REQUEST", "PERIOD basis requires coupon compounding frequency", "compounding_frequency")
    if ("yield" in market) == ("price" in market): raise BondError("INVALID_MARKET_DATA", "Market must contain exactly one of yield or price", "market")
    if "yield" in market:
        y = _number(market.get("yield"), "market.yield")
        if not -0.5 <= y <= 10: raise BondError("INVALID_YIELD_DOMAIN", "Yield must be between -0.50 and 10.0", "market.yield")
        trace = raw.get("trace", False)
        if type(trace) is not bool: raise BondError("INVALID_REQUEST", "trace must be boolean", "trace")
        defaults = tuple(x for x, present in (("redemption_amount", "redemption_amount" not in inst_raw), ("accrual_start_date", "accrual_start_date" not in inst_raw), ("business_day_convention", "business_day_convention" not in inst_raw), ("yield_basis", "yield_basis" not in raw), ("compounding_frequency", "compounding_frequency" not in raw)) if present)
        return Request(inst, settlement, snapshot, "yield", y, None, y, basis, comp, trace, defaults)
    quote = _object(market.get("price"), "market.price"); _reject_unknown(quote, {"value_per_100", "type"}, "market.price")
    target = _number(quote.get("value_per_100"), "market.price.value_per_100"); kind = quote.get("type", "CLEAN")
    if kind not in ("CLEAN", "DIRTY") or target <= 0: raise BondError("INVALID_MARKET_DATA", "Price must be positive and CLEAN or DIRTY", "market.price")
    trace = raw.get("trace", False)
    if type(trace) is not bool: raise BondError("INVALID_REQUEST", "trace must be boolean", "trace")
    defaults = tuple(x for x, present in (("redemption_amount", "redemption_amount" not in inst_raw), ("accrual_start_date", "accrual_start_date" not in inst_raw), ("business_day_convention", "business_day_convention" not in inst_raw), ("yield_basis", "yield_basis" not in raw), ("compounding_frequency", "compounding_frequency" not in raw)) if present)
    return Request(inst, settlement, snapshot, "price", target, kind, None, basis, comp, trace, defaults)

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

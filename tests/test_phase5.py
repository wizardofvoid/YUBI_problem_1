import copy
import unittest
from datetime import date, timedelta

from hypothesis import given, seed, settings, strategies as st

from bondengine.calendar import adjust, validate_calendar
from bondengine.errors import BondError
from bondengine.parsing import parse_request
from bondengine.pricing import price
from bondengine.service import load_calendar, value
from tests.test_phase1 import SAMPLE


class Phase5Tests(unittest.TestCase):
    @seed(20261205)
    @settings(max_examples=80, deadline=None)
    @given(offset=st.integers(min_value=0, max_value=364),
           rule=st.sampled_from(("FOLLOWING", "MODIFIED_FOLLOWING",
                                 "PRECEDING", "MODIFIED_PRECEDING")))
    def test_adjusted_payment_dates_obey_business_day_rule(self, offset, rule):
        calendar = load_calendar("WEEKENDS_ONLY")
        original = date(2026, 1, 1) + timedelta(days=offset)
        payment = adjust(original, rule, calendar)
        self.assertTrue(calendar.is_business_day(payment))
        if rule == "FOLLOWING":
            self.assertGreaterEqual(payment, original)
        elif rule == "PRECEDING":
            self.assertLessEqual(payment, original)
        else:
            self.assertEqual(payment.month, original.month)

    def test_weekend_adjustment_table(self):
        calendar = load_calendar("WEEKENDS_ONLY")
        cases = (
            ("2026-05-30", "FOLLOWING", "2026-06-01"),
            ("2026-05-30", "MODIFIED_FOLLOWING", "2026-05-29"),
            ("2026-08-01", "PRECEDING", "2026-07-31"),
            ("2026-08-01", "MODIFIED_PRECEDING", "2026-08-03"),
        )
        for original, rule, expected in cases:
            with self.subTest(original=original, rule=rule):
                self.assertEqual(adjust(date.fromisoformat(original), rule, calendar),
                                 date.fromisoformat(expected))

    def test_calendar_coverage_holidays_and_digest(self):
        weekend = load_calendar("WEEKENDS_ONLY")
        sample = load_calendar("SAMPLE_IN")
        self.assertEqual(sample.digest, load_calendar("SAMPLE_IN").digest)
        self.assertEqual(len(sample.digest), 64)
        self.assertEqual(sample.version, "1.0.0")
        self.assertEqual(adjust(date(2026, 1, 26), "FOLLOWING", sample), date(2026, 1, 27))
        self.assertEqual(adjust(date(2026, 1, 26), "PRECEDING", sample), date(2026, 1, 23))
        self.assertEqual(weekend.start, date.min)
        self.assertEqual(weekend.end, date.max)
        self.assertTrue(weekend.is_business_day(date(2201, 1, 1)))
        self.assertEqual(adjust(date(2201, 1, 3), "FOLLOWING", weekend), date(2201, 1, 5))
        in_memory = {"id": "WEEKENDS_ONLY", "version": "test", "coverage_start": "2201-01-01",
                     "coverage_end": "2201-12-31", "weekend_days": [5, 6], "holidays": []}
        bounded = validate_calendar("WEEKENDS_ONLY", in_memory)
        self.assertEqual(bounded.start, date(2201, 1, 1))
        for day in (date(2200, 12, 31), date(2202, 1, 1)):
            with self.subTest(day=day):
                with self.assertRaises(BondError) as caught:
                    adjust(day, "FOLLOWING", bounded)
                self.assertEqual(caught.exception.code, "CALENDAR_ERROR")

    def test_weekends_calendar_prices_beyond_old_coverage(self):
        request = copy.deepcopy(SAMPLE)
        request["instrument"].update(issue_date="2200-01-15", maturity_date="2202-01-15",
                                     business_day_convention="FOLLOWING",
                                     holiday_calendar_id="WEEKENDS_ONLY")
        request["settlement_date"] = "2200-01-15"
        self.assertGreater(value(request)["dirty_price"], 0)

    def test_pricing_rejects_mismatched_calendar(self):
        request = copy.deepcopy(SAMPLE)
        request["instrument"].update(business_day_convention="FOLLOWING",
                                     holiday_calendar_id="WEEKENDS_ONLY")
        parsed = parse_request(request)
        for calendar in (None, load_calendar("SAMPLE_IN")):
            with self.subTest(calendar=calendar):
                with self.assertRaises(BondError) as caught:
                    price(parsed, calendar)
                self.assertEqual(caught.exception.code, "CALENDAR_ERROR")
        del request["instrument"]["holiday_calendar_id"]
        request["instrument"]["business_day_convention"] = "UNADJUSTED"
        parsed_without_calendar = parse_request(request)
        with self.assertRaises(BondError) as caught:
            price(parsed_without_calendar, load_calendar("WEEKENDS_ONLY"))
        self.assertEqual(caught.exception.code, "CALENDAR_ERROR")

    def test_past_payments_need_no_calendar_coverage(self):
        request = copy.deepcopy(SAMPLE)
        request["instrument"].update(issue_date="2024-01-15", maturity_date="2026-01-15",
                                     business_day_convention="FOLLOWING",
                                     holiday_calendar_id="SAMPLE_IN")
        request["settlement_date"] = "2025-07-15"
        request["trace"] = True
        result = value(request)
        self.assertEqual(result["remaining_cash_flows"], 1)
        self.assertEqual(result["pricing_trace"][0]["contractual_date"], "2026-01-15")

    def test_original_spec_sample_uses_contractual_yield_dates(self):
        adjusted = copy.deepcopy(SAMPLE)
        adjusted["instrument"].update(business_day_convention="MODIFIED_FOLLOWING",
                                      holiday_calendar_id="SAMPLE_IN")
        adjusted["trace"] = True
        baseline = value(SAMPLE)
        result = value(adjusted)
        for field in ("dirty_price_per_100", "clean_price_per_100", "accrued_interest",
                      "macaulay_duration", "convexity"):
            self.assertEqual(result[field], baseline[field])
        self.assertEqual(result["conventions_used"]["calendar_id"], "SAMPLE_IN")
        self.assertEqual(result["conventions_used"]["calendar_version"], "1.0.0")
        calendar = load_calendar("SAMPLE_IN")
        self.assertTrue(all(calendar.is_business_day(date.fromisoformat(flow["payment_date"]))
                            for flow in result["pricing_trace"]))
        self.assertEqual(next(flow["payment_date"] for flow in result["pricing_trace"]
                              if flow["contractual_date"] == "2028-01-15"), "2028-01-17")

    def test_preceding_payment_on_settlement_is_rejected(self):
        request = copy.deepcopy(SAMPLE)
        request["instrument"].update(maturity_date="2029-01-15",
                                     business_day_convention="PRECEDING",
                                     holiday_calendar_id="WEEKENDS_ONLY")
        request["settlement_date"] = "2028-01-14"
        with self.assertRaises(BondError) as caught:
            value(request)
        self.assertEqual(caught.exception.code, "INVALID_SETTLEMENT")

    def test_weekend_settlement_entitlement_uses_contractual_date(self):
        request = copy.deepcopy(SAMPLE)
        request["instrument"].update(maturity_date="2029-01-15",
                                     business_day_convention="FOLLOWING",
                                     holiday_calendar_id="WEEKENDS_ONLY")
        request["settlement_date"] = "2028-01-16"  # Sunday, before adjusted Monday payment
        request["trace"] = True
        result = value(request)
        self.assertEqual(result["remaining_cash_flows"], 2)
        self.assertNotIn("2028-01-15", [f["contractual_date"] for f in result["pricing_trace"]])
        self.assertEqual(result["pricing_trace"][0]["contractual_date"], "2028-07-15")
        self.assertEqual(result["pricing_trace"][0]["payment_date"], "2028-07-17")
        self.assertGreater(result["pricing_trace"][0]["present_value"], 0)

    def test_calendar_and_adjustment_validation(self):
        request = copy.deepcopy(SAMPLE)
        request["instrument"]["business_day_convention"] = "FOLLOWING"
        with self.assertRaises(BondError) as caught:
            value(request)
        self.assertEqual(caught.exception.code, "CALENDAR_ERROR")
        request["instrument"]["holiday_calendar_id"] = "UNKNOWN"
        with self.assertRaises(BondError) as caught:
            value(request)
        self.assertEqual(caught.exception.code, "CALENDAR_ERROR")
        request["instrument"]["holiday_calendar_id"] = "SAMPLE_IN"
        request["instrument"]["maturity_date"] = "2031-01-15"
        with self.assertRaises(BondError) as caught:
            value(request)
        self.assertEqual(caught.exception.code, "CALENDAR_ERROR")

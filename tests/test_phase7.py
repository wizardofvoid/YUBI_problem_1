import copy
import json
import math
import os
import subprocess
import sys
import unittest
from datetime import date

from bondengine.curve_pricing import evaluate_curve
from bondengine.errors import BondError
from bondengine.models import CurveQuote
from bondengine.service import value
from tests.test_phase1 import SAMPLE


def curve_request(maturity="2026-09-10", settlement="2026-03-10"):
    request = copy.deepcopy(SAMPLE)
    request["instrument"].update(instrument_type="ZERO_COUPON", issue_date="2026-03-10",
                                 maturity_date=maturity)
    request["instrument"].pop("coupon_rate")
    request["instrument"].pop("coupon_frequency")
    request["settlement_date"] = settlement
    request["compounding_frequency"] = 2
    request["market"]["discount_curve"] = {
        "curve_date": "2026-03-10",
        "nodes": [{"date": "2027-03-10", "discount_factor": .93}],
    }
    del request["market"]["yield"]
    request["trace"] = True
    return request


class Phase7Tests(unittest.TestCase):
    def test_demo_contains_yield_and_curve_paths(self):
        run = subprocess.run([sys.executable, "-m", "bondengine", "demo"],
                             capture_output=True, text=True,
                             env={**os.environ, "PYTHONPATH": "src"})
        self.assertEqual(run.returncode, 0, run.stderr)
        rows = [json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual([row.get("pricing_method") for row in rows[:2]], ["YIELD", "CURVE"])
        self.assertEqual(rows[2]["error"]["code"], "UNSUPPORTED_CONVENTION")

    def test_log_linear_interpolation_and_null_risk(self):
        result = value(curve_request())
        self.assertEqual(result["pricing_method"], "CURVE")
        self.assertAlmostEqual(result["pricing_trace"][0]["discount_factor"],
                               .964077510866, delta=1e-12)
        self.assertAlmostEqual(result["dirty_price_per_100"], 96.4077510866, delta=1e-9)
        self.assertEqual(result["dirty_price"], result["clean_price"] + result["accrued_interest"])
        for field in ("yield_to_maturity", "macaulay_duration", "modified_duration",
                      "convexity", "dv01", "dv01_per_100"):
            self.assertIsNone(result[field])
        self.assertNotIn("solver", result)

    def test_settlement_normalization_and_factor_above_one(self):
        request = curve_request(maturity="2027-03-10", settlement="2026-09-10")
        result = value(request)
        expected = .93 / math.exp(math.log(.93) * 184 / 365)
        self.assertAlmostEqual(result["pricing_trace"][0]["discount_factor"],
                               expected, delta=1e-12)
        request["market"]["discount_curve"]["nodes"][0]["discount_factor"] = 1.05
        self.assertGreater(value(request)["dirty_price_per_100"], 100)

    def test_adjusted_payment_dates_drive_curve_discounting(self):
        request = copy.deepcopy(SAMPLE)
        request["instrument"].update(business_day_convention="MODIFIED_FOLLOWING",
                                     holiday_calendar_id="SAMPLE_IN")
        request["market"] = {"snapshot_id": "MKT-001", "currency": "INR",
                             "discount_curve": {"curve_date": "2026-03-10",
                                                "nodes": [["2030-01-20", .75]]}}
        request["trace"] = True
        adjusted = value(request)
        payment = next(flow for flow in adjusted["pricing_trace"]
                       if flow["contractual_date"] == "2028-01-15")
        self.assertEqual(payment["payment_date"], "2028-01-17")
        request["instrument"].update(business_day_convention="UNADJUSTED",
                                     holiday_calendar_id="SAMPLE_IN")
        unadjusted = value(request)
        self.assertLess(adjusted["dirty_price_per_100"], unadjusted["dirty_price_per_100"])
        self.assertEqual(adjusted["accrued_interest"], unadjusted["accrued_interest"])

    def test_curve_coverage_and_input_validation(self):
        request = curve_request(maturity="2027-09-10")
        with self.assertRaises(BondError) as caught:
            value(request)
        self.assertEqual(caught.exception.code, "INVALID_MARKET_DATA")
        request = curve_request()
        request["market"]["discount_curve"]["curve_date"] = "2026-03-11"
        with self.assertRaises(BondError) as caught:
            value(request)
        self.assertEqual(caught.exception.code, "INVALID_MARKET_DATA")
        request = curve_request()
        curve = request["market"]["discount_curve"]
        for nodes in ([], [["2026-03-10", .9]], [["2027-03-10", 0]],
                      [["2027-03-10", True]], [["2027-03-10", "0.93"]],
                      [["2027-03-10", .93], ["2027-03-10", .92]]):
            with self.subTest(nodes=nodes):
                curve["nodes"] = nodes
                with self.assertRaises(BondError) as caught:
                    value(request)
                self.assertEqual(caught.exception.code, "INVALID_MARKET_DATA")
        curve["nodes"] = [["2027-03-10", .93]]
        for extra in ({"yield_basis": "PERIOD"},):
            request.update(extra)
            with self.assertRaises(BondError): value(request)
            del request["yield_basis"]
        request["market"]["yield"] = .07
        with self.assertRaises(BondError): value(request)

    def test_adjusted_payment_must_be_within_curve(self):
        request = copy.deepcopy(SAMPLE)
        request["instrument"].update(maturity_date="2028-01-15",
                                     business_day_convention="MODIFIED_FOLLOWING",
                                     holiday_calendar_id="SAMPLE_IN")
        request["market"] = {"snapshot_id": "MKT-001", "currency": "INR",
                             "discount_curve": {"curve_date": "2026-03-10",
                                                "nodes": [["2028-01-15", .9]]}}
        with self.assertRaises(BondError) as caught:
            value(request)
        self.assertEqual(caught.exception.code, "INVALID_MARKET_DATA")

    def test_fixed_curve_rejects_compounding_and_zero_requires_it(self):
        zero = curve_request()
        del zero["compounding_frequency"]
        with self.assertRaises(BondError): value(zero)
        fixed = copy.deepcopy(SAMPLE)
        fixed["market"] = zero["market"]
        fixed["compounding_frequency"] = 2
        with self.assertRaises(BondError): value(fixed)

    def test_curve_overflow_is_structured(self):
        request = curve_request(maturity="2027-03-10")
        request["market"]["discount_curve"]["nodes"][0]["discount_factor"] = 1e308
        with self.assertRaises(BondError) as caught:
            value(request)
        self.assertEqual(caught.exception.code, "NUMERICAL_OVERFLOW")

    def test_curve_factor_underflow_does_not_silently_drop_a_payment(self):
        curve = CurveQuote(date(2026, 1, 1), (
            (date(2027, 1, 1), 1e308),
            (date(2028, 1, 1), 1e-300),
        ))
        flows = [(date(2027, 1, 1), 1.0), (date(2028, 1, 1), 1.0)]
        with self.assertRaises(BondError) as caught:
            evaluate_curve(flows, curve, date(2027, 1, 1))
        self.assertEqual(caught.exception.code, "NUMERICAL_OVERFLOW")

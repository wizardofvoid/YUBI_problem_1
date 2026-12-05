import copy
import unittest

from bondengine.errors import BondError
from bondengine.service import value
from tests.test_phase1 import SAMPLE


def request_from_start(start, maturity="2030-01-15"):
    request = copy.deepcopy(SAMPLE)
    request["instrument"].update(issue_date=start, accrual_start_date=start,
                                 maturity_date=maturity)
    request["settlement_date"] = start
    request["trace"] = True
    return request


class Phase6Tests(unittest.TestCase):
    def test_100_year_monthly_bond_with_two_short_stubs(self):
        request = request_from_start("2000-01-15", "2100-01-15")
        request["instrument"]["coupon_frequency"] = 12
        request["instrument"]["penultimate_coupon_date"] = "2099-12-16"
        request["compounding_frequency"] = 12
        result = value(request)
        self.assertEqual(result["remaining_cash_flows"], 1201)
        self.assertEqual(result["pricing_trace"][0]["contractual_date"], "2000-01-16")
        self.assertEqual(result["pricing_trace"][-1]["contractual_date"], "2100-01-15")
        self.assertEqual(result["pricing_trace"][-1]["principal_amount"], 1000)

    def test_short_and_long_first_stub_coupons(self):
        short = request_from_start("2026-03-01")
        first = value(short)["pricing_trace"][0]
        self.assertEqual(first["contractual_date"], "2026-07-15")
        self.assertAlmostEqual(first["coupon_amount"], 30.055248618785, delta=1e-11)
        long = request_from_start("2025-11-01")
        long["instrument"]["first_coupon_date"] = "2026-07-15"
        first = value(long)["pricing_trace"][0]
        self.assertEqual(first["contractual_date"], "2026-07-15")
        self.assertAlmostEqual(first["coupon_amount"], 56.304347826087, delta=1e-11)
        long["instrument"]["first_coupon_date"] = "2026-06-15"
        with self.assertRaises(BondError) as caught:
            value(long)
        self.assertEqual(caught.exception.code, "INVALID_INSTRUMENT")

    def test_accrual_method_stub_coupon_uses_day_count(self):
        request = request_from_start("2026-03-01")
        request["instrument"]["coupon_amount_method"] = "ACCRUAL"
        first = value(request)["pricing_trace"][0]
        self.assertAlmostEqual(first["coupon_amount"], 80 * 136 / 365, delta=1e-11)

    def test_short_and_long_final_stubs(self):
        for maturity, expected in (("2029-10-15", 20.0), ("2030-07-15", 80.0)):
            request = request_from_start("2025-01-15", maturity)
            request["instrument"]["penultimate_coupon_date"] = "2029-07-15"
            flows = value(request)["pricing_trace"]
            with self.subTest(maturity=maturity):
                self.assertEqual(flows[-2]["contractual_date"], "2029-07-15")
                self.assertEqual(flows[-1]["contractual_date"], maturity)
                self.assertAlmostEqual(flows[-1]["coupon_amount"], expected, delta=1e-10)
                self.assertEqual(flows[-1]["principal_amount"], 1000)

    def test_end_of_month_schedule(self):
        request = request_from_start("2026-02-28", "2028-02-29")
        request["instrument"]["end_of_month"] = True
        dates = [flow["contractual_date"] for flow in value(request)["pricing_trace"]]
        self.assertEqual(dates, ["2026-08-31", "2027-02-28",
                                 "2027-08-31", "2028-02-29"])

    def test_zero_coupon_price_and_validation(self):
        request = request_from_start("2026-03-10", "2031-03-10")
        instrument = request["instrument"]
        instrument["instrument_type"] = "ZERO_COUPON"
        instrument.pop("coupon_rate")
        instrument.pop("coupon_frequency")
        request["compounding_frequency"] = 2
        request["market"]["yield"] = .07
        result = value(request)
        self.assertAlmostEqual(result["clean_price_per_100"], 70.8918813710, delta=1e-10)
        self.assertEqual(result["dirty_price_per_100"], result["clean_price_per_100"])
        self.assertEqual(result["accrued_interest"], 0)
        self.assertEqual(result["remaining_cash_flows"], 1)
        self.assertEqual(result["pricing_trace"][0]["coupon_amount"], 0)
        self.assertEqual(result["pricing_trace"][0]["principal_amount"], 1000)
        request["market"] = {"snapshot_id": "MKT-001", "currency": "INR",
                             "price": {"value_per_100": result["clean_price_per_100"], "type": "CLEAN"}}
        self.assertAlmostEqual(value(request)["yield_to_maturity"], .07, delta=1e-10)
        request["compounding_frequency"] = 4
        self.assertNotEqual(value(request)["yield_to_maturity"], .07)
        request["compounding_frequency"] = 2
        instrument["day_count_convention"] = "ACT_ACT_ICMA"
        request["market"] = {"snapshot_id": "MKT-001", "currency": "INR", "yield": .07}
        period_price = value(request)["dirty_price_per_100"]
        request["yield_basis"] = "DAY_COUNT"
        self.assertAlmostEqual(value(request)["dirty_price_per_100"], period_price, delta=1e-9)
        request["yield_basis"] = "PERIOD"
        del request["compounding_frequency"]
        with self.assertRaises(BondError): value(request)
        request["compounding_frequency"] = 2
        instrument["coupon_frequency"] = 2
        with self.assertRaises(BondError): value(request)
        instrument.pop("coupon_frequency")
        instrument["first_coupon_date"] = "2026-09-10"
        with self.assertRaises(BondError): value(request)

    def test_periods_are_contiguous_for_all_shapes(self):
        cases = [request_from_start("2026-03-01"),
                 request_from_start("2025-11-01"),
                 request_from_start("2025-01-15", "2029-10-15"),
                 request_from_start("2025-01-15", "2030-07-15")]
        cases[1]["instrument"]["first_coupon_date"] = "2026-07-15"
        for request in cases[2:]:
            request["instrument"]["penultimate_coupon_date"] = "2029-07-15"
        for request in cases:
            flows = value(request)["pricing_trace"]
            with self.subTest(request=request["instrument"]):
                self.assertEqual(flows[0]["accrual_start"], request["instrument"]["accrual_start_date"])
                self.assertEqual(flows[-1]["accrual_end"], request["instrument"]["maturity_date"])
                self.assertTrue(all(a["accrual_end"] == b["accrual_start"]
                                    for a, b in zip(flows, flows[1:])))

    def test_icma_yield_bases_agree_for_stubs(self):
        cases = (request_from_start("2026-03-01"),
                 request_from_start("2025-11-01"),
                 request_from_start("2025-01-15", "2029-10-15"),
                 request_from_start("2025-01-15", "2030-07-15"))
        cases[1]["instrument"]["first_coupon_date"] = "2026-07-15"
        for request in cases[2:]:
            request["instrument"]["penultimate_coupon_date"] = "2029-07-15"
        for request in cases:
            request["instrument"]["day_count_convention"] = "ACT_ACT_ICMA"
            period_price = value(request)["dirty_price_per_100"]
            request["yield_basis"] = "DAY_COUNT"
            with self.subTest(instrument=request["instrument"]):
                self.assertAlmostEqual(value(request)["dirty_price_per_100"],
                                       period_price, delta=1e-8)

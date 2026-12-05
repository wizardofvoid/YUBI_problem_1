import copy
import random
import unittest
from datetime import date
from datetime import timedelta

from hypothesis import given, seed, settings, strategies as st

from bondengine.daycount import year_fraction
from bondengine.errors import BondError
from bondengine.service import value
from tests.test_phase1 import SAMPLE


class Phase4Tests(unittest.TestCase):
    def test_icma_fast_fraction_matches_reference_period_sum(self):
        grid = (date(2025, 1, 15), date(2025, 4, 15),
                date(2025, 10, 15), date(2026, 1, 15))
        generator = random.Random(20261205)
        for _ in range(100):
            offsets = sorted(generator.sample(range(366), 2))
            start = grid[0] + timedelta(days=offsets[0])
            end = grid[0] + timedelta(days=offsets[1])
            expected = sum((min(end, right) - max(start, left)).days /
                           (4 * (right - left).days)
                           for left, right in zip(grid, grid[1:])
                           if start < right and end > left)
            self.assertAlmostEqual(year_fraction(start, end, "ACT_ACT_ICMA",
                                                 grid=grid, frequency=4), expected, delta=1e-12)
        long_grid = tuple(date(2025 + k // 12, 1 + k % 12, 15)
                          for k in range(1201))
        self.assertEqual(year_fraction(long_grid[0], long_grid[-1], "ACT_ACT_ICMA",
                                       grid=long_grid, frequency=12), 100)

    @seed(20261205)
    @settings(max_examples=60, deadline=None)
    @given(days=st.integers(min_value=0, max_value=1825),
           convention=st.sampled_from(("ACT_360", "ACT_365_FIXED", "THIRTY_360_US",
                                       "THIRTY_E_360", "ACT_ACT_ISDA", "ACT_ACT_ICMA")),
           basis=st.sampled_from(("PERIOD", "DAY_COUNT")))
    def test_discount_time_property(self, days, convention, basis):
        request = copy.deepcopy(SAMPLE)
        request["settlement_date"] = (date(2025, 1, 15) + timedelta(days=days)).isoformat()
        request["instrument"]["day_count_convention"] = convention
        request["yield_basis"] = basis
        request["trace"] = True
        times = [flow["discount_time"] for flow in value(request)["pricing_trace"]]
        self.assertTrue(all(t >= 0 for t in times))
        self.assertEqual(times, sorted(times))

    def test_year_fraction_table(self):
        cases = [
            (date(2024, 1, 15), date(2024, 7, 15),
             (.505555555556, .498630136986, .5, .5, .497267759563)),
            (date(2023, 11, 15), date(2024, 5, 15),
             (.505555555556, .498630136986, .5, .5, .497619582304)),
            (date(2026, 1, 30), date(2026, 1, 31),
             (.002777777778, .002739726027, 0, 0, .002739726027)),
            (date(2026, 2, 28), date(2026, 8, 31),
             (.511111111111, .504109589041, .508333333333, .505555555556,
              .504109589041)),
        ]
        names = ("ACT_360", "ACT_365_FIXED", "THIRTY_360_US", "THIRTY_E_360", "ACT_ACT_ISDA")
        for start, end, expected in cases:
            for name, wanted in zip(names, expected):
                with self.subTest(start=start, end=end, name=name):
                    self.assertAlmostEqual(year_fraction(start, end, name), wanted, delta=1e-12)
        self.assertEqual(year_fraction(date(2026, 2, 28), date(2026, 8, 31),
                                       "THIRTY_360_US", end_of_month=True), .5)

    def test_sample_coupon_and_yield_basis_variants(self):
        for method, basis, expected in (
            ("PERIODIC", "DAY_COUNT", 101.6076792761),
            ("ACCRUAL", "PERIOD", 101.6545628554),
            ("ACCRUAL", "DAY_COUNT", 101.6317264312),
        ):
            request = copy.deepcopy(SAMPLE)
            request["instrument"]["coupon_amount_method"] = method
            request["yield_basis"] = basis
            with self.subTest(method=method, basis=basis):
                self.assertAlmostEqual(value(request)["clean_price_per_100"], expected, delta=1e-8)

    def test_icma_bases_agree_and_discount_times_are_ordered(self):
        for convention in ("ACT_360", "ACT_365_FIXED", "THIRTY_360_US",
                           "THIRTY_E_360", "ACT_ACT_ISDA", "ACT_ACT_ICMA"):
            request = copy.deepcopy(SAMPLE)
            request["instrument"]["day_count_convention"] = convention
            request["trace"] = True
            for basis in ("PERIOD", "DAY_COUNT"):
                request["yield_basis"] = basis
                result = value(request)
                times = [flow["discount_time"] for flow in result["pricing_trace"]]
                with self.subTest(convention=convention, basis=basis):
                    self.assertTrue(all(t >= 0 for t in times))
                    self.assertEqual(times, sorted(times))
                if basis == "PERIOD":
                    period_price = result["dirty_price_per_100"]
                elif convention == "ACT_ACT_ICMA":
                    self.assertAlmostEqual(result["dirty_price_per_100"], period_price, delta=1e-9)

    def test_zero_discount_time_rejects_price_input(self):
        request = copy.deepcopy(SAMPLE)
        request["instrument"].update(issue_date="2025-01-31", maturity_date="2026-01-31",
                                     coupon_rate=0, coupon_frequency=1,
                                     day_count_convention="THIRTY_360_US")
        request["settlement_date"] = "2026-01-30"
        request["yield_basis"] = "DAY_COUNT"
        request["market"] = {"snapshot_id": "MKT-001", "currency": "INR",
                             "price": {"value_per_100": 100, "type": "DIRTY"}}
        with self.assertRaises(BondError) as caught:
            value(request)
        self.assertEqual(caught.exception.code, "INVALID_SETTLEMENT")

    def test_ambiguous_day_counts_are_rejected(self):
        for name in ("ACT/ACT", "30/360"):
            request = copy.deepcopy(SAMPLE)
            request["instrument"]["day_count_convention"] = name
            with self.assertRaises(BondError) as caught:
                value(request)
            self.assertEqual(caught.exception.code, "UNSUPPORTED_CONVENTION")

    def test_price_to_yield_round_trip_for_new_conventions(self):
        for convention in ("ACT_360", "ACT_365_FIXED", "THIRTY_360_US",
                           "THIRTY_E_360", "ACT_ACT_ISDA", "ACT_ACT_ICMA"):
            for method in ("PERIODIC", "ACCRUAL"):
                for basis in ("PERIOD", "DAY_COUNT"):
                    request = copy.deepcopy(SAMPLE)
                    request["instrument"]["day_count_convention"] = convention
                    request["instrument"]["coupon_amount_method"] = method
                    request["yield_basis"] = basis
                    clean = value(request)["clean_price_per_100"]
                    request["market"] = {"snapshot_id": "MKT-001", "currency": "INR",
                                         "price": {"value_per_100": clean, "type": "CLEAN"}}
                    with self.subTest(convention=convention, method=method, basis=basis):
                        self.assertAlmostEqual(value(request)["yield_to_maturity"], .075, delta=1e-10)

    def test_day_count_basis_allows_independent_compounding_frequency(self):
        request = copy.deepcopy(SAMPLE)
        request["yield_basis"] = "DAY_COUNT"
        request["compounding_frequency"] = 4
        result = value(request)
        self.assertEqual(result["conventions_used"]["compounding_frequency"], 4)
        request["yield_basis"] = "PERIOD"
        with self.assertRaises(BondError):
            value(request)

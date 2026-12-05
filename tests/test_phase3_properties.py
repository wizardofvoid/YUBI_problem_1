import copy
import random
import unittest
from datetime import date, timedelta
from decimal import Decimal
from hypothesis import given, seed, settings, strategies as st

from bondengine.service import value
from bondengine.parsing import parse_request
from bondengine.pricing import _schedule
from tests.reference.decimal_pricer import regular_price
from tests.test_phase1 import SAMPLE


class Phase3Properties(unittest.TestCase):
    @seed(20261205)
    @settings(max_examples=40, deadline=None)
    @given(rate=st.floats(min_value=0, max_value=.20, allow_nan=False),
           yield_rate=st.floats(min_value=-.20, max_value=.50, allow_nan=False))
    def test_hypothesis_price_decreases_with_yield(self, rate, yield_rate):
        request = copy.deepcopy(SAMPLE)
        request["instrument"]["coupon_rate"] = rate
        request["market"]["yield"] = yield_rate
        lower = value(request)["dirty_price_per_100"]
        request["market"]["yield"] = yield_rate + .001
        self.assertLess(value(request)["dirty_price_per_100"], lower)

    def test_regular_bond_invariants_against_decimal(self):
        generator = random.Random(20261205)
        for case in range(100):
            request = copy.deepcopy(SAMPLE)
            instrument = request["instrument"]
            frequency = generator.choice((1, 2, 4, 12))
            instrument["coupon_frequency"] = frequency
            instrument["coupon_rate"] = generator.uniform(0, .16)
            instrument["face_value"] = generator.uniform(100, 10000)
            instrument["redemption_amount"] = instrument["face_value"]
            years = generator.randint(2, 20)
            instrument["maturity_date"] = date(2025 + years, 1, 15).isoformat()
            settlement = date(2025, 1, 15) + timedelta(days=generator.randint(0, 340))
            request["settlement_date"] = settlement.isoformat()
            request["market"]["yield"] = generator.uniform(-.2, .5)
            with self.subTest(case=case):
                result = value(request)
                reference, _ = regular_price(
                    instrument["face_value"], instrument["coupon_rate"], frequency,
                    date(2025, 1, 15), date.fromisoformat(instrument["maturity_date"]),
                    settlement, request["market"]["yield"],
                )
                self.assertAlmostEqual(result["dirty_price_per_100"],
                                       float(reference / Decimal(str(instrument["face_value"])) * 100), delta=1e-6)
                self.assertEqual(result["dirty_price"], round(result["clean_price"] + result["accrued_interest"], 2))
                self.assertGreater(result["remaining_cash_flows"], 0)
                self.assertLessEqual(result["remaining_cash_flows"], years * frequency)
                schedule = _schedule(parse_request(request))
                periods = list(zip(schedule, schedule[1:]))
                self.assertEqual(schedule[0], date(2025, 1, 15))
                self.assertEqual(schedule[-1], date.fromisoformat(instrument["maturity_date"]))
                self.assertTrue(all(start < end for start, end in periods))
                self.assertTrue(all(left[1] == right[0] for left, right in zip(periods, periods[1:])))
                traced = copy.deepcopy(request)
                traced["trace"] = True
                flows = value(traced)["pricing_trace"]
                self.assertEqual(len(flows), result["remaining_cash_flows"])
                self.assertEqual(flows[-1]["contractual_date"], instrument["maturity_date"])
                self.assertAlmostEqual(flows[-1]["amount"] - instrument["face_value"] * instrument["coupon_rate"] / frequency,
                                       instrument["redemption_amount"], delta=1e-8)
                self.assertEqual([flow["contractual_date"] for flow in flows],
                                 sorted(flow["contractual_date"] for flow in flows))
                higher = copy.deepcopy(request)
                higher["market"]["yield"] += .0001
                self.assertLess(value(higher)["dirty_price_per_100"], result["dirty_price_per_100"])

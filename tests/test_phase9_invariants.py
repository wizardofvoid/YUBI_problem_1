"""Checks for invariants not explicitly exercised by earlier phase tests."""

import copy
import math
import unittest

from bondengine.service import value
from tests.test_phase1 import SAMPLE


class Phase9InvariantTests(unittest.TestCase):
    def test_inv_09_successful_result_contains_no_nonfinite_number(self):
        result = value(SAMPLE)

        def check(item):
            if isinstance(item, dict):
                for member in item.values():
                    check(member)
            elif isinstance(item, list):
                for member in item:
                    check(member)
            elif isinstance(item, float):
                self.assertTrue(math.isfinite(item))

        check(result)

    def test_inv_11_analytical_risk_matches_finite_differences(self):
        request = copy.deepcopy(SAMPLE)
        center = value(request)
        step = 1e-4
        request["market"]["yield"] += step
        upper = value(request)["dirty_price_per_100"]
        request["market"]["yield"] -= 2 * step
        lower = value(request)["dirty_price_per_100"]
        price = center["dirty_price_per_100"]
        duration = (lower - upper) / (2 * step * price)
        convexity = (upper + lower - 2 * price) / (step * step * price)
        self.assertAlmostEqual(duration, center["modified_duration"], delta=1e-6)
        self.assertAlmostEqual(convexity, center["convexity"], delta=1e-4)

    def test_inv_12_demand_scenario_does_not_change_bond_price(self):
        request = copy.deepcopy(SAMPLE)
        baseline = value(request)
        request["instrument"]["instrument_id"] = "DEMAND-SCENARIO"
        from bondengine.demand import estimate
        estimate({"reference_price": 100, "reference_quantity": 1000,
                  "proposed_price": 105, "elasticity": 1.2})
        request["instrument"]["instrument_id"] = SAMPLE["instrument"]["instrument_id"]
        self.assertEqual(value(request), baseline)

    def test_inv_14_request_uses_its_own_market_snapshot(self):
        first = copy.deepcopy(SAMPLE)
        second = copy.deepcopy(SAMPLE)
        second["market"]["snapshot_id"] = "OTHER-SNAPSHOT"
        second["market"]["yield"] = .12
        before = value(first)
        after = value(second)
        self.assertEqual(value(first), before)
        self.assertEqual(after["market_snapshot_id"], "OTHER-SNAPSHOT")
        self.assertLess(after["dirty_price_per_100"], before["dirty_price_per_100"])

    def test_inv_15_face_and_redemption_scale_unrounded_price(self):
        request = copy.deepcopy(SAMPLE)
        request["trace"] = True
        original = sum(flow["present_value"] for flow in value(request)["pricing_trace"])
        request["instrument"]["redemption_amount"] = request["instrument"]["face_value"]
        request["instrument"]["face_value"] *= 7
        request["instrument"]["redemption_amount"] *= 7
        scaled = sum(flow["present_value"] for flow in value(request)["pricing_trace"])
        self.assertAlmostEqual(scaled, original * 7, delta=1e-8)


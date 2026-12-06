import json, unittest
from bondengine.demand import estimate
from bondengine.errors import BondError
from bondengine.service import value
from bondengine.pricing import _evaluate, _solve

SAMPLE = json.load(open("data/samples/bond.json", encoding="utf-8"))

class Phase2Tests(unittest.TestCase):
    def test_risk_measures(self):
        r = value(SAMPLE)
        self.assertAlmostEqual(r["macaulay_duration"], 3.3567779048, places=8)
        self.assertAlmostEqual(r["modified_duration"], 3.2354485829, places=8)
        self.assertAlmostEqual(r["convexity"], 12.9729420689, places=8)
        self.assertAlmostEqual(r["dv01"], 0.3326812862, places=8)

    def test_price_to_yield_round_trip(self):
        clean = value(SAMPLE)["clean_price_per_100"]
        request = json.loads(json.dumps(SAMPLE)); request["market"] = {"snapshot_id": "MKT-001", "currency": "INR", "price": {"value_per_100": clean, "type": "CLEAN"}}
        result = value(request)
        self.assertAlmostEqual(result["yield_to_maturity"], 0.075, places=10)
        self.assertEqual(result["solver"]["solver_method"], "BRENT")
        repriced = json.loads(json.dumps(SAMPLE))
        repriced["market"]["yield"] = result["yield_to_maturity"]
        self.assertAlmostEqual(value(repriced)["clean_price_per_100"], clean, delta=1e-9)

    def test_domain_rejection(self):
        request = json.loads(json.dumps(SAMPLE)); request["market"] = {"snapshot_id": "MKT-001", "currency": "INR", "price": {"value_per_100": 0.000000001, "type": "DIRTY"}}
        with self.assertRaises(BondError): value(request)

    def test_solver_accepts_prices_at_both_yield_bounds(self):
        for boundary in (-0.5, 10.0):
            target = _evaluate([100.0], [1.0], boundary, 1)[0]
            with self.subTest(boundary=boundary):
                solved, iterations, residual = _solve(target, [100.0], [1.0], 1)
                self.assertEqual(solved, boundary)
                self.assertEqual(iterations, 0)
                self.assertLessEqual(abs(residual), 1e-9)
        for outside in (-0.5001, 10.0001):
            target = _evaluate([100.0], [1.0], outside, 1)[0]
            with self.subTest(outside=outside):
                with self.assertRaises(BondError) as caught:
                    _solve(target, [100.0], [1.0], 1)
                self.assertEqual(caught.exception.code, "INVALID_YIELD_DOMAIN")

    def test_solver_tiny_long_horizon_kernel(self):
        amounts, exponents, y, m = [1000.0], [200.0], 9.9, 12
        target = _evaluate(amounts, exponents, y, m)[0]
        solved, _, residual = _solve(target, amounts, exponents, m)
        self.assertAlmostEqual(solved, y, places=8)
        self.assertLessEqual(abs(residual), 1e-9)

    def test_solver_handles_underflow_and_zero_discount_time(self):
        from bondengine.pricing import _solve
        with self.assertRaises(BondError) as caught:
            _solve(1e-320, [1000.0], [1200.0], 12)
        self.assertEqual(caught.exception.code, "INVALID_YIELD_DOMAIN")
        with self.assertRaises(BondError) as caught:
            _solve(100.0, [100.0], [0.0], 2)
        self.assertEqual(caught.exception.code, "INVALID_SETTLEMENT")

    def test_one_year_yield_precision(self):
        from bondengine.pricing import _solve
        solved, _, residual = _solve(100 / 1.1, [100.0], [1.0], 1)
        self.assertLess(abs(solved - 0.1), 1e-10)
        self.assertLessEqual(abs(residual), 1e-9)

    def test_underflowed_present_value_is_structured_error(self):
        request = json.loads(json.dumps(SAMPLE))
        request["instrument"].update(face_value=1e-20, redemption_amount=1e-20, coupon_rate=0, coupon_frequency=12,
                                     issue_date="2025-01-15", maturity_date="2125-01-15")
        request["settlement_date"] = "2025-01-15"
        request["market"]["yield"] = 10.0
        with self.assertRaises(BondError) as caught:
            value(request)
        self.assertEqual(caught.exception.code, "NUMERICAL_OVERFLOW")

    def test_demand(self):
        result = estimate({"reference_price": 100, "reference_quantity": 1000, "proposed_price": 102, "elasticity": 1.5})
        self.assertAlmostEqual(result["estimated_quantity"], 970.732885271249, places=9)
        self.assertAlmostEqual(result["demand_change_percent"], -2.926711472875, places=9)
        self.assertAlmostEqual(result["slope"], -14.275483606930, places=9)
        self.assertEqual(estimate({"reference_price": 100, "reference_quantity": 0, "proposed_price": 102, "elasticity": 1.5})["estimated_quantity"], 0)

    def test_demand_rejects_boolean_and_string_inputs(self):
        base = {"reference_price": 100, "reference_quantity": 1000, "proposed_price": 102, "elasticity": 1.5}
        for bad in (True, "100"):
            with self.assertRaises(BondError) as caught:
                estimate({**base, "reference_price": bad})
            self.assertEqual(caught.exception.code, "INVALID_DEMAND_INPUT")

    def test_demand_handles_extreme_but_finite_price_ratio(self):
        result = estimate({"reference_price": 1e300, "reference_quantity": 0, "proposed_price": 1e-300, "elasticity": 0})
        self.assertEqual(result["estimated_quantity"], 0)
        self.assertEqual(result["demand_change_percent"], 0)

    def test_demand_revenue_is_rounded(self):
        result = estimate({"reference_price": 1.234, "reference_quantity": 1, "proposed_price": 1.234, "elasticity": 0})
        self.assertEqual(result["scenario_revenue"], 1.23)

if __name__ == "__main__": unittest.main()

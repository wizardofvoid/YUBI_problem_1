import unittest

from bondengine.starter import price_bond


SAMPLE = {"instrument_id": "T", "face_value": 1000, "coupon_rate": 0.08, "coupon_frequency": 2, "issue_date": "2025-01-15", "maturity_date": "2030-01-15", "settlement_date": "2026-03-10", "yield": 0.075, "day_count_convention": "ACT_365_FIXED", "business_day_convention": "UNADJUSTED"}


class StarterTests(unittest.TestCase):
    def test_determinism_and_reconciliation(self):
        first = price_bond(SAMPLE)
        self.assertEqual(first, price_bond(dict(SAMPLE)))
        self.assertEqual(first["dirty_price"], round(first["clean_price"] + first["accrued_interest"], 2))
        self.assertEqual(first["dirty_price"], 1028.24)

    def test_price_falls_as_yield_rises(self):
        high = dict(SAMPLE, yield_=0.08)
        high["yield"] = high.pop("yield_")
        self.assertLess(price_bond(high)["dirty_price"], price_bond(SAMPLE)["dirty_price"])

    def test_unsupported_convention_rejected(self):
        with self.assertRaises(ValueError):
            price_bond(dict(SAMPLE, day_count_convention="ACT_ACT_ICMA"))


if __name__ == "__main__":
    unittest.main()

import unittest

import QuantLib as ql

from bondengine.service import value
from tests.test_phase1 import SAMPLE


class QuantLibReferenceTests(unittest.TestCase):
    def test_sample_with_matching_coupon_conventions(self):
        schedule = ql.Schedule(
            ql.Date(15, 1, 2025), ql.Date(15, 1, 2030),
            ql.Period(ql.Semiannual), ql.NullCalendar(),
            ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Backward, False,
        )
        counter = ql.ActualActual(ql.ActualActual.ISMA, schedule)
        bond = ql.FixedRateBond(0, 1000, schedule, [0.08], counter,
                                ql.Unadjusted, 100, ql.Date(15, 1, 2025))
        settlement = ql.Date(10, 3, 2026)
        result = value(SAMPLE)
        comparisons = {
            "clean_price_per_100": ql.BondFunctions.cleanPrice(bond, .075, counter, ql.Compounded, ql.Semiannual, settlement),
            "macaulay_duration": ql.BondFunctions.duration(bond, .075, counter, ql.Compounded, ql.Semiannual, ql.Duration.Macaulay, settlement),
            "modified_duration": ql.BondFunctions.duration(bond, .075, counter, ql.Compounded, ql.Semiannual, ql.Duration.Modified, settlement),
            "convexity": ql.BondFunctions.convexity(bond, .075, counter, ql.Compounded, ql.Semiannual, settlement),
        }
        self.assertAlmostEqual(result["accrued_interest"] / 10, bond.accruedAmount(settlement), delta=.001)
        for field, expected in comparisons.items():
            with self.subTest(field=field):
                self.assertAlmostEqual(result[field], expected, delta=1e-6)

    def test_thirty_360_usa_february_case(self):
        value = ql.Thirty360(ql.Thirty360.USA).yearFraction(
            ql.Date(28, 2, 2026), ql.Date(31, 8, 2026))
        self.assertEqual(value, .5)

import copy
import unittest

import QuantLib as ql

from bondengine.service import value
from tests.test_phase1 import SAMPLE


class Phase4QuantLibTests(unittest.TestCase):
    def test_accrual_coupons_and_day_count_yield_against_quantlib(self):
        schedule = ql.Schedule(
            ql.Date(15, 1, 2025), ql.Date(15, 1, 2030),
            ql.Period(ql.Semiannual), ql.NullCalendar(), ql.Unadjusted,
            ql.Unadjusted, ql.DateGeneration.Backward, False,
        )
        settlement = ql.Date(10, 3, 2026)
        counters = {
            "ACT_360": ql.Actual360(),
            "ACT_365_FIXED": ql.Actual365Fixed(),
            "THIRTY_360_US": ql.Thirty360(ql.Thirty360.USA),
            "THIRTY_E_360": ql.Thirty360(ql.Thirty360.European),
            "ACT_ACT_ISDA": ql.ActualActual(ql.ActualActual.ISDA),
            "ACT_ACT_ICMA": ql.ActualActual(ql.ActualActual.ISMA, schedule),
        }
        for name, counter in counters.items():
            request = copy.deepcopy(SAMPLE)
            request["instrument"]["day_count_convention"] = name
            request["instrument"]["coupon_amount_method"] = "ACCRUAL"
            request["yield_basis"] = "DAY_COUNT"
            result = value(request)
            bond = ql.FixedRateBond(0, 1000, schedule, [.08], counter,
                                    ql.Unadjusted, 100, ql.Date(15, 1, 2025))
            expected_clean = ql.BondFunctions.cleanPrice(
                bond, .075, counter, ql.Compounded, ql.Semiannual, settlement)
            expected_accrued = bond.accruedAmount(settlement)
            with self.subTest(day_count=name):
                self.assertAlmostEqual(result["clean_price_per_100"], expected_clean, delta=1e-6)
                self.assertAlmostEqual(result["accrued_interest"] / 10, expected_accrued,
                                       delta=.001)

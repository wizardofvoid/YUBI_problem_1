import copy
import unittest

import QuantLib as ql

from bondengine.service import value
from tests.test_phase1 import SAMPLE


def qdate(text):
    year, month, day = map(int, text.split("-"))
    return ql.Date(day, month, year)


class Phase6QuantLibTests(unittest.TestCase):
    def test_final_stubs_and_end_of_month_prices(self):
        cases = (
            ("2025-01-15", "2029-10-15", "2029-07-15", False),
            ("2025-01-15", "2030-07-15", "2029-07-15", False),
            ("2026-02-28", "2028-02-29", None, True),
        )
        for issue, maturity, penultimate, eom in cases:
            request = copy.deepcopy(SAMPLE)
            request["instrument"].update(issue_date=issue, maturity_date=maturity,
                                          day_count_convention="ACT_ACT_ICMA",
                                          end_of_month=eom)
            request["settlement_date"] = issue
            if penultimate:
                request["instrument"]["penultimate_coupon_date"] = penultimate
            schedule = ql.Schedule(
                qdate(issue), qdate(maturity), ql.Period(ql.Semiannual),
                ql.NullCalendar(), ql.Unadjusted, ql.Unadjusted,
                ql.DateGeneration.Backward, eom, ql.Date(),
                qdate(penultimate) if penultimate else ql.Date(),
            )
            counter = ql.ActualActual(ql.ActualActual.ISMA, schedule)
            bond = ql.FixedRateBond(0, 1000, schedule, [.08], counter,
                                    ql.Unadjusted, 100, qdate(issue))
            expected = ql.BondFunctions.cleanPrice(
                bond, .075, counter, ql.Compounded, ql.Semiannual, qdate(issue))
            with self.subTest(maturity=maturity, penultimate=penultimate, eom=eom):
                self.assertAlmostEqual(value(request)["clean_price_per_100"], expected, delta=1e-6)

    def test_zero_coupon_price(self):
        request = copy.deepcopy(SAMPLE)
        request["instrument"].update(instrument_type="ZERO_COUPON",
                                     issue_date="2026-03-10", maturity_date="2031-03-10")
        request["instrument"].pop("coupon_rate")
        request["instrument"].pop("coupon_frequency")
        request["settlement_date"] = "2026-03-10"
        request["market"]["yield"] = .07
        request["compounding_frequency"] = 2
        schedule = ql.Schedule(qdate("2026-03-10"), qdate("2031-03-10"),
                               ql.Period(ql.Semiannual), ql.NullCalendar(),
                               ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Backward, False)
        counter = ql.ActualActual(ql.ActualActual.ISMA, schedule)
        bond = ql.ZeroCouponBond(0, ql.NullCalendar(), 1000,
                                 qdate("2031-03-10"), ql.Unadjusted, 100,
                                 qdate("2026-03-10"))
        expected = ql.BondFunctions.cleanPrice(
            bond, .07, counter, ql.Compounded, ql.Semiannual, qdate("2026-03-10"))
        self.assertAlmostEqual(value(request)["clean_price_per_100"], expected, delta=1e-6)

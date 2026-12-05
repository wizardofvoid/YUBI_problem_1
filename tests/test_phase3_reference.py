import json, unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from bondengine.service import value
from tests.reference.decimal_pricer import regular_price

SAMPLE = json.loads(Path("data/samples/bond.json").read_text())

class Phase3ReferenceTests(unittest.TestCase):
    def test_decimal_oracle_matches_sample(self):
        i = SAMPLE["instrument"]
        dirty, accrued = regular_price(i["face_value"], i["coupon_rate"], i["coupon_frequency"], date.fromisoformat(i["issue_date"]), date.fromisoformat(i["maturity_date"]), date.fromisoformat(SAMPLE["settlement_date"]), SAMPLE["market"]["yield"])
        result = value(SAMPLE)
        self.assertAlmostEqual(float(dirty / Decimal("10")), result["dirty_price_per_100"], places=9)
        self.assertAlmostEqual(float(accrued), result["accrued_interest"], places=2)

    def test_reference_spread_of_regular_bonds(self):
        for offset in range(1, 7):
            request = json.loads(json.dumps(SAMPLE))
            request["settlement_date"] = (date(2026, 3, 10) + timedelta(days=offset)).isoformat()
            i = request["instrument"]
            dirty, _ = regular_price(i["face_value"], i["coupon_rate"], i["coupon_frequency"], date.fromisoformat(i["issue_date"]), date.fromisoformat(i["maturity_date"]), date.fromisoformat(request["settlement_date"]), request["market"]["yield"])
            self.assertAlmostEqual(float(dirty / Decimal("10")), value(request)["dirty_price_per_100"], places=9)

if __name__ == "__main__": unittest.main()

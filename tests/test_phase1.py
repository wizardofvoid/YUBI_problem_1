import json, os, subprocess, sys, unittest
from pathlib import Path
from bondengine.errors import BondError
from bondengine.service import value
from bondengine.parsing import parse_json

SAMPLE = json.loads(Path("data/samples/bond.json").read_text())

class Phase1Tests(unittest.TestCase):
    def test_golden_sample(self):
        r = value(SAMPLE)
        self.assertAlmostEqual(r["dirty_price_per_100"], 102.8238519870, places=9)
        self.assertEqual(r["accrued_interest"], 11.93)
        self.assertAlmostEqual(r["clean_price_per_100"], 101.6304818213, places=9)
        self.assertEqual(r["remaining_cash_flows"], 8)

    def test_deterministic_and_reconciled(self):
        a, b = value(SAMPLE), value(json.loads(json.dumps(SAMPLE)))
        self.assertEqual(a, b)
        self.assertEqual(a["dirty_price"], a["clean_price"] + a["accrued_interest"])

    def test_rejects_unknown_and_unsupported(self):
        with self.assertRaises(BondError): value(dict(SAMPLE, typo=True))
        with self.assertRaises(BondError): value(dict(SAMPLE, instrument=dict(SAMPLE["instrument"], day_count_convention="ACT/ACT")))
        with self.assertRaises(BondError): value(dict(SAMPLE, instrument=dict(SAMPLE["instrument"], instrument_type="ZERO_COUPON")))
        with self.assertRaises(BondError): value({"instrument_id": "T", "face_value": 1000, "coupon_rate": 0.08, "coupon_frequency": 2, "issue_date": "2025-01-15", "maturity_date": "2030-01-15", "day_count_convention": "ACT_365_FIXED", "settlement_date": "2026-03-10", "yield": 0.075, "redemption_amount": 1100})
        with self.assertRaises(BondError): value(dict(SAMPLE, trace="false"))
        with self.assertRaises(BondError): value(dict(SAMPLE, instrument=dict(SAMPLE["instrument"], end_of_month="false")))

    def test_defaults_report_only_omitted_fields(self):
        explicit = json.loads(json.dumps(SAMPLE))
        explicit["instrument"]["redemption_amount"] = 1000
        explicit["instrument"]["accrual_start_date"] = "2025-01-15"
        explicit["instrument"]["business_day_convention"] = "UNADJUSTED"
        explicit["yield_basis"] = "PERIOD"
        explicit["compounding_frequency"] = 2
        self.assertNotIn("redemption_amount", value(explicit)["conventions_used"]["defaults_applied"])
        periodic = dict(SAMPLE, instrument=dict(SAMPLE["instrument"], coupon_amount_method="PERIODIC"))
        self.assertEqual(value(periodic)["remaining_cash_flows"], 8)
        self.assertEqual(value(dict(SAMPLE, instrument=dict(SAMPLE["instrument"], coupon_amount_method="ACCRUAL")))["remaining_cash_flows"], 8)

    def test_settlement_and_flow_bound(self):
        with self.assertRaises(BondError): value(dict(SAMPLE, settlement_date="2030-01-15"))
        bad = json.loads(json.dumps(SAMPLE)); bad["instrument"]["maturity_date"] = "3026-01-15"; bad["settlement_date"] = "2026-03-10"
        with self.assertRaises(BondError): value(bad)
        over_century = json.loads(json.dumps(SAMPLE))
        over_century["instrument"]["maturity_date"] = "2125-01-16"
        with self.assertRaises(BondError): value(over_century)

    def test_cli_rejected_request_has_exit_two(self):
        path = Path("tmp/phase1-invalid.json"); path.parent.mkdir(exist_ok=True); path.write_text(json.dumps(dict(SAMPLE, typo=True)))
        run = subprocess.run([sys.executable, "-m", "bondengine", "price", "--input", str(path)], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": "src"})
        self.assertEqual(run.returncode, 2); self.assertIn("INVALID_REQUEST", run.stderr)

    def test_duplicate_json_key_rejected(self):
        with self.assertRaises(BondError): parse_json('{"instrument": {}, "instrument": {}}')

    def test_half_cent_uses_binary_float_rounding(self):
        request = json.loads(json.dumps(SAMPLE))
        request["instrument"].update(face_value=2.675, redemption_amount=2.675, coupon_rate=0,
                                     issue_date="2025-01-15", maturity_date="2026-01-15")
        request["settlement_date"] = "2025-01-15"
        request["market"]["yield"] = 0
        self.assertEqual(value(request)["dirty_price"], 2.67)

if __name__ == "__main__": unittest.main()

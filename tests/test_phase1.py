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
        self.assertAlmostEqual(r["accrued_interest"] / 10, 1.1933701657, places=9)
        self.assertAlmostEqual(r["clean_price_per_100"], 101.6304818213, places=9)
        self.assertEqual(r["remaining_cash_flows"], 8)

    def test_deterministic_and_reconciled(self):
        a, b = value(SAMPLE), value(json.loads(json.dumps(SAMPLE)))
        self.assertEqual(a, b)
        self.assertAlmostEqual(a["dirty_price_per_100"], a["clean_price_per_100"] + a["accrued_interest"] / 10, places=12)

    def test_rejects_unknown_and_unsupported(self):
        with self.assertRaises(BondError): value(dict(SAMPLE, typo=True))
        with self.assertRaises(BondError): value(dict(SAMPLE, instrument=dict(SAMPLE["instrument"], day_count_convention="ACT_ACT_ISDA")))
        with self.assertRaises(BondError): value(dict(SAMPLE, instrument=dict(SAMPLE["instrument"], instrument_type="ZERO_COUPON")))
        periodic = dict(SAMPLE, instrument=dict(SAMPLE["instrument"], coupon_amount_method="PERIODIC"))
        self.assertEqual(value(periodic)["remaining_cash_flows"], 8)
        with self.assertRaises(BondError): value(dict(SAMPLE, instrument=dict(SAMPLE["instrument"], coupon_amount_method="ACCRUAL")))

    def test_settlement_and_flow_bound(self):
        with self.assertRaises(BondError): value(dict(SAMPLE, settlement_date="2030-01-15"))
        bad = json.loads(json.dumps(SAMPLE)); bad["instrument"]["maturity_date"] = "3026-01-15"; bad["settlement_date"] = "2026-03-10"
        with self.assertRaises(BondError): value(bad)

    def test_cli_rejected_request_has_exit_two(self):
        path = Path("tmp/phase1-invalid.json"); path.parent.mkdir(exist_ok=True); path.write_text(json.dumps(dict(SAMPLE, typo=True)))
        run = subprocess.run([sys.executable, "-m", "bondengine", "price", "--input", str(path)], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": "src"})
        self.assertEqual(run.returncode, 2); self.assertIn("INVALID_REQUEST", run.stderr)

    def test_duplicate_json_key_rejected(self):
        with self.assertRaises(BondError): parse_json('{"instrument": {}, "instrument": {}}')

if __name__ == "__main__": unittest.main()

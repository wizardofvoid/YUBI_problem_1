"""Run five deliberate source mutations in isolated temporary copies."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = (
    ("off_by_one_act_360", "daycount.py", "return days / 360", "return (days + 1) / 360",
     "tests.test_phase4.Phase4Tests.test_year_fraction_table"),
    ("following_goes_preceding", "calendar.py", "following = seek(1)", "following = seek(-1)",
     "tests.test_phase5.Phase5Tests.test_weekend_adjustment_table"),
    ("drop_accrual", "pricing.py", "accrued = coupon_unit / frequency * phi(dates[period_index], s)",
     "accrued = 0.0", "tests.test_phase1.Phase1Tests.test_golden_sample"),
    ("drop_redemption", "pricing.py", "principal = i.redemption_amount if d == i.maturity_date else 0.0",
     "principal = 0.0", "tests.test_phase1.Phase1Tests.test_golden_sample"),
    ("drop_periodic_coupon", "pricing.py", "coupon = coupon_unit / frequency * _phi(i, grid, frequency, start, end)",
     "coupon = 0.0", "tests.test_phase1.Phase1Tests.test_golden_sample"),
)


def main():
    results = []
    with TemporaryDirectory() as directory:
        isolated = Path(directory) / "src"
        shutil.copytree(ROOT / "data", Path(directory) / "data")
        for name, filename, old, new, test in MUTATIONS:
            if isolated.exists():
                shutil.rmtree(isolated)
            shutil.copytree(ROOT / "src", isolated)
            target = isolated / "bondengine" / filename
            source = target.read_text(encoding="utf-8")
            if source.count(old) != 1:
                raise AssertionError(f"mutation anchor changed: {name}")
            env = {**os.environ, "PYTHONPATH": os.pathsep.join(
                (str(isolated), str(ROOT), str(ROOT / ".phase3-deps"),
                 os.environ.get("PYTHONPATH", "")))}
            baseline = subprocess.run([sys.executable, "-m", "unittest", test], cwd=ROOT,
                                      env=env, capture_output=True, text=True, timeout=30)
            if baseline.returncode != 0:
                raise AssertionError(f"unmodified test failed: {name}\n{baseline.stderr}")
            target.write_text(source.replace(old, new), encoding="utf-8")
            run = subprocess.run([sys.executable, "-m", "unittest", test], cwd=ROOT,
                                 env=env, capture_output=True, text=True, timeout=30)
            if run.returncode == 0 or "FAIL:" not in run.stderr or "ERROR:" in run.stderr:
                raise AssertionError(f"mutation survived or failed before assertion: {name}\n{run.stderr}")
            results.append({"mutation": name, "caught_by": test})
    print(json.dumps({"mutations_killed": len(results), "results": results}, indent=2))


if __name__ == "__main__":
    main()

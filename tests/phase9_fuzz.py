"""Black-box randomized and mutated JSON CLI checks; prints the seed for replay."""

import copy
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SEED = int(os.environ.get("BONDENGINE_FUZZ_SEED", str(random.SystemRandom().randrange(2**32))))
COUNT = int(os.environ.get("BONDENGINE_FUZZ_CASES", "100"))
LIMIT = float(os.environ.get("BONDENGINE_FUZZ_TIMEOUT", "3"))


def cases(rng, sample):
    yield "{}"
    yield "[]"
    yield "null"
    yield "{" + '"x":0,' * 20000 + '"x":1}'
    for index in range(COUNT):
        request = copy.deepcopy(sample)
        mutation = index % 8
        if mutation == 0:
            request.pop(rng.choice(tuple(request)))
        elif mutation == 1:
            request["instrument"].pop(rng.choice(tuple(request["instrument"])))
        elif mutation == 2:
            request["market"]["yield"] = rng.choice([1e308, -1e308, "NaN", None, True])
        elif mutation == 3:
            request["instrument"]["coupon_frequency"] = rng.choice([0, 1000000, -1, 3])
        elif mutation == 4:
            request["instrument"]["maturity_date"] = rng.choice(["9999-12-31", "2024-01-01", "invalid"])
        elif mutation == 5:
            request["instrument"]["face_value"] = rng.choice([1e-300, 1e300, 0, False])
        elif mutation == 6:
            request["market"]["discount_curve"] = {"curve_date": "2025-01-01", "nodes":
                [["2026-01-01", 1e-300]] * rng.choice([0, 2, 10001])}
            request["market"].pop("yield", None)
        else:
            request["instrument"]["unexpected"] = [rng.random() for _ in range(100)]
        yield json.dumps(request, allow_nan=False)


def main():
    rng = random.Random(SEED)
    sample = json.loads((ROOT / "data/samples/bond.json").read_text(encoding="utf-8"))
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    with TemporaryDirectory() as directory:
        path = Path(directory) / "input.json"
        for number, payload in enumerate(cases(rng, sample), 1):
            path.write_text(payload, encoding="utf-8")
            start = time.monotonic()
            try:
                run = subprocess.run([sys.executable, "-m", "bondengine", "price", "--input", str(path)],
                                     capture_output=True, text=True, env=env, timeout=LIMIT, cwd=ROOT)
            except subprocess.TimeoutExpired as exc:
                raise AssertionError(f"case {number} timed out; seed={SEED}") from exc
            assert run.returncode in (0, 1, 2), (number, run.returncode, SEED)
            assert "Traceback" not in run.stdout + run.stderr, (number, SEED)
            assert time.monotonic() - start < LIMIT, (number, SEED)
    report = {"seed": SEED, "cases": number, "timeout_seconds": LIMIT,
              "status": "passed"}
    (ROOT / "benchmarks/results/phase9-fuzz.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()

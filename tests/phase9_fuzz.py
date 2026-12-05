"""Black-box randomized and mutated JSON CLI checks; prints the seed for replay."""

import copy
import json
import math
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
    yield "{}", 2
    yield "[]", 2
    yield "null", 2
    yield "{" + '"x":0,' * 20000 + '"x":1}', 2
    for index in range(COUNT):
        request = copy.deepcopy(sample)
        mutation = index % 9
        if mutation == 0:
            request.pop("instrument")
        elif mutation == 1:
            request["instrument"].pop("face_value")
        elif mutation == 2:
            request["market"]["yield"] = rng.choice(["NaN", None, True, "bad"])
        elif mutation == 3:
            request["instrument"]["coupon_frequency"] = rng.choice([0, 1000000, -1, 3])
        elif mutation == 4:
            request["instrument"]["maturity_date"] = rng.choice(["9999-12-31", "2024-01-01", "invalid"])
        elif mutation == 5:
            request["instrument"]["face_value"] = rng.choice([0, False, -1, "bad"])
        elif mutation == 6:
            request["market"]["discount_curve"] = {"curve_date": "2025-01-01", "nodes":
                [["2026-01-01", 1e-300]] * rng.choice([0, 2, 10001])}
            request["market"].pop("yield", None)
        elif mutation == 7:
            request["instrument"]["unexpected"] = [rng.random() for _ in range(100)]
        else:
            request["market"]["snapshot_id"] = f"FUZZ-{index}"
        yield json.dumps(request, allow_nan=False), (0 if mutation == 8 else 2)


def strict_json(text):
    return json.loads(text, parse_constant=lambda value: (_ for _ in ()).throw(
        AssertionError(f"non-finite JSON value: {value}")))


def assert_finite(item):
    if isinstance(item, dict):
        for value in item.values():
            assert_finite(value)
    elif isinstance(item, list):
        for value in item:
            assert_finite(value)
    elif isinstance(item, float):
        assert math.isfinite(item), item


def main():
    rng = random.Random(SEED)
    sample = json.loads((ROOT / "data/samples/bond.json").read_text(encoding="utf-8"))
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    with TemporaryDirectory() as directory:
        path = Path(directory) / "input.json"
        for number, (payload, expected_exit) in enumerate(cases(rng, sample), 1):
            path.write_text(payload, encoding="utf-8")
            start = time.monotonic()
            try:
                run = subprocess.run([sys.executable, "-m", "bondengine", "price", "--input", str(path)],
                                     capture_output=True, text=True, env=env, timeout=LIMIT, cwd=ROOT)
            except subprocess.TimeoutExpired as exc:
                raise AssertionError(f"case {number} timed out; seed={SEED}") from exc
            assert run.returncode == expected_exit, (number, run.returncode, expected_exit, SEED)
            assert "Traceback" not in run.stdout + run.stderr, (number, SEED)
            if run.returncode == 0:
                result = strict_json(run.stdout)
                assert isinstance(result, dict) and "dirty_price" in result, (number, SEED)
                assert_finite(result)
            else:
                error = strict_json(run.stderr)["error"]
                assert error["code"] != "INTERNAL_ERROR", (number, SEED)
            assert time.monotonic() - start < LIMIT, (number, SEED)
    report = {"seed": SEED, "cases": number, "timeout_seconds": LIMIT,
              "status": "passed"}
    (ROOT / "benchmarks/results/phase9-fuzz.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()

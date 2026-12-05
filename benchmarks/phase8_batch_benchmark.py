"""Measured cache and ordered batch throughput on a fixed mixed workload."""

import hashlib
import json
import os
import platform
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bondengine.batch import iter_batch
from bondengine.cache import ContractCache
from bondengine.service import value


def main():
    count = int(os.environ.get("BONDENGINE_PHASE8_ROWS", "10000"))
    if count < 1:
        raise SystemExit("BONDENGINE_PHASE8_ROWS must be positive")
    sample = json.loads((ROOT / "data/samples/bond.json").read_text(encoding="utf-8"))
    lines = (ROOT / "data/samples/portfolio.jsonl").read_text(encoding="utf-8").splitlines()
    cache = ContractCache()
    for _ in range(200):
        value(sample, cache=None)
        value(sample, cache=cache)
    timings = {}
    for name, chosen_cache in (("uncached_repricing", None), ("cached_repricing", cache)):
        start = time.perf_counter()
        for _ in range(count):
            value(sample, cache=chosen_cache)
        seconds = time.perf_counter() - start
        timings[name] = {"rows": count, "seconds": seconds, "rows_per_second": count / seconds}

    for workers in (1, 4):
        digest = hashlib.sha256()
        success = errors = 0
        start = time.perf_counter()
        for row, ok in iter_batch((lines[i % len(lines)] for i in range(count)), workers=workers):
            digest.update(row.encode("utf-8") + b"\n")
            success += ok
            errors += not ok
        seconds = time.perf_counter() - start
        timings[f"mixed_batch_{workers}_workers"] = {
            "rows": count, "success": success, "errors": errors,
            "seconds": seconds, "rows_per_second": count / seconds,
            "sha256": digest.hexdigest(),
        }

    report = {
        "environment": {"platform": platform.platform(), "python": platform.python_version(),
                        "processor": platform.processor(), "logical_cores": os.cpu_count()},
        "seed": 20261205,
        "warmup_iterations": 200,
        "repetitions": 1,
        "workloads": timings,
    }
    output = ROOT / "benchmarks/results/phase9-batch.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

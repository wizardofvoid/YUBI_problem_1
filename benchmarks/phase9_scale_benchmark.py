"""Sequential and parallel mixed JSON Lines throughput at SPEC workload sizes."""

import hashlib
import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from bondengine.batch import iter_batch
from evidence import provenance


def main():
    lines = (ROOT / "data/samples/portfolio.jsonl").read_text(encoding="utf-8").splitlines()
    results = {}
    for count in (1000, 10000, 100000):
        runs = []
        for order in ((1, 4), (4, 1)):
            outputs = {}
            for workers in order:
                digest = hashlib.sha256()
                successes = errors = 0
                start = time.perf_counter()
                for row, ok in iter_batch((lines[i % len(lines)] for i in range(count)), workers=workers):
                    digest.update(row.encode("utf-8") + b"\n")
                    successes += ok
                    errors += not ok
                elapsed = time.perf_counter() - start
                outputs[str(workers)] = {"seconds": elapsed, "rows_per_second": count / elapsed,
                                         "successes": successes, "errors": errors,
                                         "sha256": digest.hexdigest()}
            runs.append({"order": order, "measurements": outputs})
        if len({run["measurements"][str(workers)]["sha256"]
                for run in runs for workers in (1, 4)}) != 1:
            raise AssertionError(f"worker output mismatch at {count} rows")
        results[str(count)] = {
            "runs": runs,
            "median_seconds": {str(workers): statistics.median(
                run["measurements"][str(workers)]["seconds"] for run in runs)
                for workers in (1, 4)},
            "successes": runs[0]["measurements"]["1"]["successes"],
            "errors": runs[0]["measurements"]["1"]["errors"],
        }
    report = {"seed": 20261205, "repetitions": 2, "workers": [1, 4],
              "environment": {"python": platform.python_version(),
                              "platform": platform.platform(), "processor": platform.processor(),
                              "logical_cores": os.cpu_count()},
              "provenance": provenance(ROOT, Path(__file__),
                                       [ROOT / "data/samples/portfolio.jsonl"]),
              "workloads": results}
    output = ROOT / "benchmarks/results/phase9-scale-paired.json"
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

"""Sequential and parallel mixed JSON Lines throughput at SPEC workload sizes."""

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


def main():
    lines = (ROOT / "data/samples/portfolio.jsonl").read_text(encoding="utf-8").splitlines()
    results = {}
    for count in (1000, 10000, 100000):
        outputs = {}
        for workers in (1, 4):
            digest = hashlib.sha256()
            start = time.perf_counter()
            for row, _ in iter_batch((lines[i % len(lines)] for i in range(count)), workers=workers):
                digest.update(row.encode("utf-8") + b"\n")
            elapsed = time.perf_counter() - start
            outputs[str(workers)] = {"seconds": elapsed, "rows_per_second": count / elapsed,
                                     "sha256": digest.hexdigest()}
        if outputs["1"]["sha256"] != outputs["4"]["sha256"]:
            raise AssertionError(f"worker output mismatch at {count} rows")
        results[str(count)] = outputs
    report = {"seed": 20261205, "repetitions": 1, "workers": [1, 4],
              "environment": {"python": platform.python_version(),
                              "platform": platform.platform(), "processor": platform.processor(),
                              "logical_cores": os.cpu_count()},
              "workloads": results}
    output = ROOT / "benchmarks/results/phase9-scale.json"
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

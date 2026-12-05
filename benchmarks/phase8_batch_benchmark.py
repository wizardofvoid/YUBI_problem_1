"""Measured cache and ordered batch throughput on a fixed mixed workload."""

import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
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
    def reprice(chosen_cache):
        start = time.perf_counter()
        for _ in range(count):
            value(sample, cache=chosen_cache)
        return time.perf_counter() - start

    def batch(workers):
        digest = hashlib.sha256()
        success = errors = 0
        start = time.perf_counter()
        for row, ok in iter_batch((lines[i % len(lines)] for i in range(count)), workers=workers):
            digest.update(row.encode("utf-8") + b"\n")
            success += ok
            errors += not ok
        seconds = time.perf_counter() - start
        return {
            "rows": count, "success": success, "errors": errors,
            "seconds": seconds, "rows_per_second": count / seconds,
            "sha256": digest.hexdigest(),
        }

    runs = []
    for repetition in range(4):
        price_order = ("uncached_repricing", "cached_repricing")
        worker_order = (1, 4)
        if repetition % 2:
            price_order = price_order[::-1]
            worker_order = worker_order[::-1]
        measurements = {}
        for name in price_order:
            seconds = reprice(None if name == "uncached_repricing" else cache)
            measurements[name] = {"rows": count, "seconds": seconds,
                                  "rows_per_second": count / seconds}
        for workers in worker_order:
            measurements[f"mixed_batch_{workers}_workers"] = batch(workers)
        runs.append({"price_order": price_order, "worker_order": worker_order,
                     "measurements": measurements})
    hashes = {run["measurements"][f"mixed_batch_{workers}_workers"]["sha256"]
              for run in runs for workers in (1, 4)}
    if len(hashes) != 1:
        raise AssertionError("Sequential and parallel batch outputs differ")
    timings = {name: {"rows": count,
                      "median_seconds": statistics.median(run["measurements"][name]["seconds"]
                                                          for run in runs),
                      "median_rows_per_second": statistics.median(
                          run["measurements"][name]["rows_per_second"] for run in runs)}
               for name in runs[0]["measurements"]}
    def git(*args):
        return subprocess.check_output(("git", *args), cwd=ROOT, text=True).strip()

    source = hashlib.sha256()
    for path in sorted((ROOT / "src").rglob("*.py")):
        source.update(path.relative_to(ROOT).as_posix().encode())
        source.update(path.read_bytes())
    source.update(Path(__file__).read_bytes())

    report = {
        "environment": {"platform": platform.platform(), "python": platform.python_version(),
                        "processor": platform.processor(), "logical_cores": os.cpu_count()},
        "seed": 20261205,
        "warmup_iterations": 200,
        "repetitions": len(runs),
        "invocation": [sys.executable, *sys.argv],
        "source": {"git_head": git("rev-parse", "HEAD"),
                   "git_dirty_paths": git("status", "--porcelain").splitlines(),
                   "sha256_src_and_benchmark": source.hexdigest()},
        "inputs": {"bond_sha256": hashlib.sha256(
            (ROOT / "data/samples/bond.json").read_bytes()).hexdigest(),
                   "portfolio_sha256": hashlib.sha256(
                       (ROOT / "data/samples/portfolio.jsonl").read_bytes()).hexdigest()},
        "output_hash_verified": True,
        "runs": runs,
        "workloads": timings,
    }
    output = ROOT / "benchmarks/results" / (
        "phase9-batch-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

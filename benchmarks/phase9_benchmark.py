"""Final focused measurements: cold kernel, warm repricing, solver and memory."""

import copy
import json
import os
import platform
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bondengine.cache import ContractCache
from bondengine.service import value


def measure(operation, count, warmup=100):
    for _ in range(warmup):
        operation()
    samples = []
    started = time.perf_counter()
    for _ in range(count):
        before = time.perf_counter_ns()
        operation()
        samples.append((time.perf_counter_ns() - before) / 1e6)
    seconds = time.perf_counter() - started
    samples.sort()
    return {"operations": count, "seconds": seconds, "per_second": count / seconds,
            "p50_ms": samples[int((count - 1) * .50)],
            "p95_ms": samples[int((count - 1) * .95)],
            "p99_ms": samples[int((count - 1) * .99)]}


def main():
    count = int(os.environ.get("BONDENGINE_PHASE9_ITERATIONS", "10000"))
    if count < 1:
        raise SystemExit("BONDENGINE_PHASE9_ITERATIONS must be positive")
    sample = json.loads((ROOT / "data/samples/bond.json").read_text(encoding="utf-8"))
    long_bond = copy.deepcopy(sample)
    long_bond["instrument"]["maturity_date"] = "2035-01-15"
    cache = ContractCache()
    price_request = copy.deepcopy(sample)
    price_request["market"] = {"snapshot_id": "MKT-001", "currency": "INR",
                               "price": {"value_per_100": value(sample)["dirty_price_per_100"],
                                         "type": "DIRTY"}}
    solver_iterations = []

    def solve():
        solver_iterations.append(value(price_request, cache=cache)["solver"]["iterations"])

    workloads = {
        "cold_uncached": measure(lambda: value(long_bond, cache=None), count),
        "warm_repricing_10y": measure(lambda: value(long_bond, cache=cache), count),
        "yield_solving": measure(solve, min(count, 1000)),
    }
    tracemalloc.start()
    memory_cache = ContractCache()
    for _ in range(min(count, 1000)):
        value(long_bond, cache=memory_cache)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    report = {
        "seed": 20261205, "warmup_iterations": 100, "repetitions": 1,
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "processor": platform.processor(), "logical_cores": os.cpu_count()},
        "workloads": workloads,
        "cache": {"hits": cache.hits, "misses": cache.misses,
                  "hit_rate": cache.hits / (cache.hits + cache.misses),
                  "peak_traced_bytes_1000_reprices": peak},
        "solver_iterations": {"min": min(solver_iterations), "max": max(solver_iterations),
                              "mean": statistics.mean(solver_iterations)},
        "targets": {"warm_repricing_10y_at_least_10000_per_second":
                    workloads["warm_repricing_10y"]["per_second"] >= 10000},
    }
    output = ROOT / "benchmarks/results/phase9-final.json"
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

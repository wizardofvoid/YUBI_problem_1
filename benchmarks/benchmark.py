"""Repeatable current kernel timings; this is evidence, not a performance target."""

import json
import os
import platform
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from bondengine.parsing import parse_request
from bondengine.pricing import price
from bondengine.service import value
from evidence import provenance, write_audit

SAMPLES = {}


def percentile(sorted_values, percentile_rank):
    return sorted_values[min(len(sorted_values) - 1, int((len(sorted_values) - 1) * percentile_rank))]


def measure(operation, count, name):
    for _ in range(100):
        operation()
    samples = []
    start_all = time.perf_counter_ns()
    for _ in range(count):
        start = time.perf_counter_ns()
        operation()
        samples.append((time.perf_counter_ns() - start) / 1_000_000)
    elapsed = (time.perf_counter_ns() - start_all) / 1_000_000_000
    samples.sort()
    SAMPLES[name] = samples
    return {
        "operations": count,
        "p50_ms": percentile(samples, .50),
        "p95_ms": percentile(samples, .95),
        "p99_ms": percentile(samples, .99),
        "operations_per_second": count / elapsed,
    }


def main():
    count = int(os.environ.get("BONDENGINE_BENCHMARK_ITERATIONS", "1000"))
    if count <= 0:
        raise SystemExit("BONDENGINE_BENCHMARK_ITERATIONS must be positive")
    request = json.loads((ROOT / "data/samples/bond.json").read_text(encoding="utf-8"))
    parsed = parse_request(request)
    identical = price(parsed) == value(request)
    if not identical:
        raise AssertionError("Kernel and service valuation disagree")
    report = {
        "seed": 20261205,
        "warmup_iterations": 100,
        "repetitions": 1,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor(),
            "logical_cores": os.cpu_count(),
        },
        "workloads": {
            "pricing_kernel": measure(lambda: price(parsed), count, "pricing_kernel"),
            "single_request": measure(lambda: value(request), count, "single_request"),
            "batch_loop_100": measure(lambda: [value(request) for _ in range(100)], count, "batch_loop_100"),
        },
    }
    output = ROOT / "benchmarks/results/phase9-kernel.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_audit(output.with_name("phase9-kernel-audit.json"),
                provenance(ROOT, Path(__file__), [ROOT / "data/samples/bond.json"]),
                SAMPLES, {"kernel_equals_service": identical})
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

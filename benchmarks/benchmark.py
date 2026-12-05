import json, os, platform, statistics, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bondengine.service import value

request = json.loads((Path(__file__).resolve().parents[1] / "data/samples/bond.json").read_text())
iterations = int(os.environ.get("BONDENGINE_BENCHMARK_ITERATIONS", "1000"))
times = []
for _ in range(iterations):
    start = time.perf_counter_ns(); value(request); times.append((time.perf_counter_ns() - start) / 1_000_000)
ordered = sorted(times)
percentile = lambda p: ordered[min(len(ordered) - 1, int(len(ordered) * p))]
result = {"iterations": iterations, "environment": {"python": platform.python_version(), "platform": platform.platform()}, "latency_ms": {"p50": percentile(.50), "p95": percentile(.95), "p99": percentile(.99)}, "throughput_per_second": iterations / (sum(times) / 1000)}
print(json.dumps(result, sort_keys=True, indent=2))

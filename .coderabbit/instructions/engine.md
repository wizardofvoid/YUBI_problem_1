\---

id: engine

name: Engine correctness

paths:

  - "src/\*\*"

\---

Check behaviour against [SPEC.md](http://SPEC.md) and [ARCHITECTURE.md](http://ARCHITECTURE.md). Flag wrong day-count,

schedule or settlement logic, rounding before output, silently ignored

inputs and sample-specific hardcoding.
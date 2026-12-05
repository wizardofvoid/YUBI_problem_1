# High-Precision Bond Pricing Engine: Architecture and Detailed Design

**Design version:** 2.0 (implementation-ready)
**Runtime:** Python 3.13, standard library only in the engine
**Source of truth:** `SPEC.md` Final, revision 1, for financial behaviour. This file says how to build it.

---

## 1. Shape of the system

A modular monolith run as a command-line application in one Docker image. No database, service or network access at run time.

```mermaid
flowchart TD
    CLI[cli: argparse, files, JSON] --> BATCH[batch: process pool]
    CLI --> SVC[service: orchestration + cache]
    BATCH --> SVC
    SVC --> PARSE[parsing: validation]
    SVC --> SCH[schedule + cashflows]
    SVC --> PR[pricing: yield, curve]
    SVC --> SOL[solver]
    SVC --> RISK[risk]
    SCH --> CONV[daycount + calendar]
    PR --> CONV
    CLI --> DEM[demand]
```

**Dependency rules**
1. Imports point downward only. `models` and `errors` can be imported by anything.
2. Below `service`, no module reads files, the clock or environment variables, or logs.
3. `solver` receives a function and knows nothing about bonds.
4. `demand` imports only `models` and `errors`.

## 2. Package layout

```text
src/bondengine/
  __main__.py            # entry point, guarded by if __name__ == "__main__"
  models.py              # enums and frozen dataclasses
  errors.py              # BondError(code, message, field)
  parsing.py             # dict -> ValuationRequest, all input validation
  conventions/
    daycount.py          # year_fraction
    calendar.py          # Calendar, adjust
  schedules/
    grid.py              # add_months, ReferenceGrid
    generator.py         # coupon periods
  cashflows/generator.py # flows, entitlement, accrued
  pricing/
    yield_pricing.py     # exponents, present values, log price
    curve_pricing.py     # interpolation and discounting
  solvers/brent.py
  risk/analytics.py
  demand/elasticity.py
  service.py             # value(), LRU of contractual data
  serialization.py       # rounding and JSON encoding
  batch/executor.py
  cli/commands.py
```

Tests, benchmarks, data and root files follow SPEC §17. Start with one file per row. Split only when a file becomes hard to read.

## 3. Domain types

All are `@dataclass(frozen=True, slots=True)`; collections are tuples or frozensets.

```python
class Instrument:
    instrument_id: str
    instrument_type: InstrumentType
    currency: str
    face_value: float
    redemption_amount: float            # default resolved
    coupon_rate: float                  # 0.0 for zero-coupon
    coupon_frequency: int | None
    coupon_amount_method: CouponMethod
    issue_date: date
    accrual_start_date: date            # default resolved
    first_coupon_date: date | None
    penultimate_coupon_date: date | None
    maturity_date: date
    day_count: DayCount
    business_day: BusinessDay
    calendar_id: str | None
    end_of_month: bool

class YieldQuote:  value: float
class PriceQuote:  per_100: float; kind: PriceType
class CurveQuote:  curve_date: date; nodes: tuple[tuple[date, float], ...]

class ValuationRequest:
    instrument: Instrument
    settlement: date
    snapshot_id: str
    quote: YieldQuote | PriceQuote | CurveQuote
    yield_basis: YieldBasis
    compounding_frequency: int | None
    trace: bool

class Calendar:
    id: str; version: str; digest: str
    weekend: frozenset[int]; holidays: frozenset[date]
    start: date; end: date

class ReferenceGrid:   dates: tuple[date, ...]      # ascending quasi-coupon dates
class CouponPeriod:    start: date; end: date; payment: date; year_fraction: float
class CashFlow:        contractual: date; payment: date; coupon: float; principal: float
class Contract:        grid: ReferenceGrid; periods: tuple[CouponPeriod, ...]; flows: tuple[CashFlow, ...]
class Settlement:      flows: tuple[CashFlow, ...]; accrued: float
class YieldEvaluation: exponents: tuple[float, ...]; pvs: tuple[float, ...]; dirty: float
```

`Contract` is cacheable. `Settlement` and `YieldEvaluation` live for one request only.

## 4. Function contracts

```python
parse_request(raw: Mapping) -> ValuationRequest
year_fraction(a, b, convention, *, grid=None, frequency=None, end_of_month=False) -> float
adjust(d: date, rule: BusinessDay, calendar: Calendar | None) -> date
build_grid(instrument, grid_frequency: int) -> ReferenceGrid
build_periods(instrument, grid, calendar) -> tuple[CouponPeriod, ...]
build_flows(instrument, grid, periods) -> tuple[CashFlow, ...]
settle(instrument, contract, settlement: date) -> Settlement
exponents(instrument, grid, flows, settlement, basis, m) -> tuple[float, ...]
evaluate_yield(amounts, w, y, m) -> YieldEvaluation
log_price(amounts, w, y, m) -> float
evaluate_curve(flows, curve: CurveQuote, settlement) -> CurveEvaluation
solve(g: Callable[[float], float], lo, hi) -> RootResult
risk(evaluation: YieldEvaluation, y, m) -> RiskMeasures
value(request, calendar, cache) -> ValuationResult
```

All raise `BondError` for expected failures.

## 5. Algorithms

### 5.1 Month arithmetic and grid

```text
add_months(anchor, n, eom):
    (year, month) = anchor shifted by n months
    last = days in (year, month)
    day = last if eom and anchor is a month end, else min(anchor.day, last)

anchor = penultimate_coupon_date or maturity_date
step   = 12 / grid_frequency
g(k)   = add_months(anchor, k * step, eom)        # always from the anchor
grid   = g(k) from the last date <= accrual_start to the first date >= maturity
```

`grid_frequency` is `coupon_frequency` for fixed-rate bonds and `compounding_frequency` for zero-coupon bonds.

### 5.2 Contractual boundaries

| Case | Boundaries |
|---|---|
| Zero-coupon | `[accrual_start, maturity]`; first and penultimate dates are rejected |
| No first coupon date | accrual_start, grid dates in (accrual_start, anchor], then maturity if different |
| First coupon date F | accrual_start, F, grid dates in (F, anchor], then maturity if different |

Validate: `accrual_start < F ≤ anchor`, F on the grid, `accrual_start < penultimate < maturity`.

Every period end is adjusted for payment, so the calendar must cover all of them.

### 5.3 Day count and period fraction

`year_fraction` dispatches on the enum to the definitions in SPEC §4.1. Require `a ≤ b`; return 0 when equal. ICMA requires `grid` and `frequency`.

```text
phi(x, y) = sum over grid periods R overlapping [x, y]:
                alpha(overlap) / alpha(R)
```

Coupons and accrued interest follow SPEC §6 using `phi` or `alpha`.

### 5.4 Settlement

```text
for each flow:
    if flow.contractual <= s: seller's, skip
    if flow.payment <= s:     raise INVALID_SETTLEMENT
    keep
accrued = computed on the period with start <= s < end
```

### 5.5 Discount time

```text
tau(d)    = k + alpha(g_k, d) / alpha(g_k, g_k+1),   g_k <= d < g_k+1   (bisect)
PERIOD    : w_i = tau(t_i) - tau(s)
DAY_COUNT : w_i = m * alpha(s, t_i)
```

`t_i` is the contractual date. A property test asserts `w_i ≥ 0` and non-decreasing for every convention. A failure there is a bug to investigate, not something to clamp.

### 5.6 Yield pricing

```python
lb = math.log1p(y / m)
pvs = tuple(cf * math.exp(-wi * lb) for cf, wi in zip(amounts, w))
dirty = math.fsum(pvs)

# for the solver: does not underflow
terms = [math.log(cf) - wi * lb for cf, wi in zip(amounts, w) if cf > 0]
top = max(terms)
log_p = top + math.log(math.fsum(math.exp(t - top) for t in terms))
```

### 5.7 Yield solve

```text
if max(w) == 0: raise INVALID_SETTLEMENT          # price independent of yield
target = input per 100, plus accrued per 100 if CLEAN; must be > 0
g(y)   = log_price(y) - ln(target)                 # amounts per 100 of face
if |g(endpoint)| <= 1e-9: return that endpoint
if g(-0.50) < 0 or g(10.0) > 0: raise INVALID_YIELD_DOMAIN
Brent until width <= 1e-12 or g == 0, at most 100 iterations
accept only if |g| <= 1e-9, else SOLVER_NON_CONVERGENCE
```

Then evaluate once at the solved yield and compute risk from those present values.

### 5.8 Curve

Prepend `(curve_date, 1.0)`, store ACT/365F times and `ln D`, find the interval with `bisect`, interpolate linearly. Check coverage of settlement and every adjusted payment date. `PV = CF × exp(lnD(p) − lnD(s))`.

### 5.9 Risk and demand

Risk follows SPEC §9, using unrounded values.

```text
x          = -elasticity * ln(P / P0)
Q          = Q0 * exp(x)
demand %   = 100 * expm1(x)          # defined even when Q0 = 0
price %    = 100 * (P / P0 - 1)
revenue    = P * Q
slope      = -elasticity * Q / P
```

Overflow maps to `NUMERICAL_OVERFLOW`.

## 6. Orchestration and cache

```python
def value(req, calendar, cache):
    key = (req.instrument, grid_frequency(req), calendar.digest if calendar else None)
    contract = cache.get_or_build(key, lambda: build_contract(req, calendar))
    st = settle(req.instrument, contract, req.settlement)
    match req.quote:
        case YieldQuote():  ...  # exponents -> evaluate_yield -> risk
        case PriceQuote():  ...  # exponents -> solve -> evaluate_yield -> risk
        case CurveQuote():  ...  # evaluate_curve; yield and risk are None
    return assemble(...)         # unrounded; check every float is finite
```

- Cache: `OrderedDict` LRU, default capacity 10,000 entries, configurable, with hit and miss counters. Tune after measuring memory.
- Only successful builds are stored.
- `digest` is SHA-256 of the canonical calendar content, so an edited file cannot reuse old data even if its version was not bumped.

## 7. Input and output boundary

### 7.1 Parsing rules

- `json.loads(..., parse_float=Decimal, parse_constant=reject, object_pairs_hook=reject_duplicates)`.
- Reject booleans where numbers are expected (`bool` is a subclass of `int`).
- Reject values that become infinite as floats.
- Maturity is at most 1,200 months after accrual start.
- `compounding_frequency` is required for zero-coupon bonds.
- With a curve quote, reject `yield_basis`; allow `compounding_frequency` only for zero-coupon bonds.
- `max_age_seconds` needs both timestamps, with time zones. A snapshot later than the evaluation time is `INVALID_MARKET_DATA`.

Calendar file:

```json
{"id": "SAMPLE_IN", "version": "1", "weekend": ["SAT", "SUN"],
 "start": "2000-01-01", "end": "2060-12-31", "holidays": ["2026-01-26"]}
```

`WEEKENDS_ONLY` covers the full date range.

### 7.2 Serialization

- Round half-even to the places in SPEC §11, using `Decimal(float)` inside `localcontext(prec=400)`. The default 28 digits raises `InvalidOperation` on large values.
- Money fields: prices, accrued, coupon and principal amounts. Per-100 prices: 10 places. Yield: 12. Durations, convexity and both DV01 fields: 10.
- Displayed clean = rounded dirty − rounded accrued.
- Emit fixed-point JSON numbers with a small custom encoder, never through `float`. Fixed key order; normalise −0 to 0.

### 7.3 Errors and exit codes

```json
{"code": "INVALID_SETTLEMENT", "message": "Settlement must precede maturity", "field": "settlement_date"}
```

Codes are those in SPEC §12. Exit 0 on success, 2 on a request or domain error, 1 on an unexpected failure. A batch exits 0 when it completes, even with error rows, and prints counts to stderr.

## 8. Batch execution

`ProcessPoolExecutor.map` reads the **whole input** before returning the first result on Python 3.13, so do not use it for batches. Use a bounded window:

```python
pending = deque()
for chunk in chunked(lines, chunk_size):
    pending.append(pool.submit(run_chunk, chunk))
    if len(pending) >= 2 * workers:
        yield from pending.popleft().result()   # input order preserved
while pending:
    yield from pending.popleft().result()
```

- Create the pool with the `spawn` context so behaviour does not depend on the platform default.
- A worker initializer loads calendars and creates that worker's cache.
- Workers receive raw lines and return encoded lines, so little is pickled.
- Each row: `{"line": n, "ok": true, "result": {…}}` or `{"line": n, "ok": false, "error": {…}}`.
- A worker catches `BondError` per record. An unexpected exception becomes an `INTERNAL_ERROR` row with the traceback on stderr. A crashed worker process ends the run with exit 1.
- `--workers 1` runs in-process and is the baseline.
- Start with chunk size 200, then tune from measurements.

`INTERNAL_ERROR` is a batch reporting code, not a financial one.

## 9. Commands and build

```bash
python -m bondengine price  --input data/samples/bond.json
python -m bondengine yield  --input data/samples/price_request.json
python -m bondengine batch  --input data/samples/portfolio.jsonl --workers 4
python -m bondengine demand --input data/samples/demand.json
python -m bondengine demo
python -m bondengine benchmark
```

| Target | Does |
|---|---|
| `make run` | Build image, run `demo` |
| `make test` | Run the test stage, including QuantLib and Hypothesis |
| `make benchmark` | Run workloads, write results with environment details |

- Multi-stage Dockerfile: runtime stage has the engine only; test stage adds test dependencies.
- Pin the base image by digest and dependencies in `uv.lock`.
- A `QuantLib` 1.44 binary wheel for Linux x86-64 was downloadable on 4 December. It has not been installed or tested here.
- `demo` covers fixed, zero-coupon, stub, curve, yield solve, demand and one rejected request.

## 10. Verification

All 16 invariants in SPEC §14 each get at least one test named after it (`test_inv_03_...`), so a reviewer can trace them.

| Folder | Invariants |
|---|---|
| `property/` | 02–08, 11, 15, 16 |
| `concurrency/` | 01, 10 |
| `adversarial/` | 09, 13 |
| `unit/` | 12, 14 |

**Regression tests for known traps** (write these first):

| Trap | Test |
|---|---|
| Absolute price test accepts a wrong yield | 100-year monthly zero priced at y = 9.9 must solve back to 9.9 |
| Zero discount time | `THIRTY_360_US`, settle 30 Jan, mature 31 Jan: price-to-yield is rejected |
| Zero-coupon cache collision | Same instrument, two compounding frequencies, one cache: results match uncached runs |
| Large-value rounding | A value near 1e30 serialises |
| Month drift | Month-end anchors across February |
| Batch memory | First output appears before the input generator is exhausted |

Tolerances are in SPEC §15. The golden values there are not yet checked against QuantLib; do that in stage 4, before more code depends on them.

## 11. Performance

Measure kernel, single request and batch separately, so parsing, scheduling, serialization and process costs are visible. Targets and workloads are in SPEC §16. Profile before changing anything. Likely hot spots, unmeasured: date arithmetic, discounting loop, JSON and decimal rounding.

## 12. Build order

| Stage | Work | Hours | Done when |
|---|---|---:|---|
| 1 | Skeleton, Docker, lockfile, Make, `models`, `errors` | 2 | `make run` and `make test` pass on an empty demo |
| 2 | Day counts, calendars, business-day rules | 4 | Unit tests pass |
| 3 | Regular grid, periods, flows, settlement | 4 | Schedule invariants pass |
| 4 | Parsing, yield pricing, solver, risk, serialization, CLI | 5 | Golden values match, QuantLib cross-check run |
| 5 | Stubs and end-of-month | 4 | Irregular cases match references |
| 6 | Curve and demand | 3 | Both commands work |
| 7 | Property, adversarial and reference suites | 5 | All delivered invariants pass |
| 8 | Cache, batch, benchmarks | 4 | Identical parallel output, measured numbers |
| 9 | README, SUBMISSION.md, clean-clone check | 3 | Fresh clone runs in under 3 minutes |
| | **Total** | **34** | |

**Checkpoints (IST)**
- **Saturday 15:00:** stage 4 done. This is a submittable minimum.
- **Sunday 09:00:** features frozen.
- **Sunday 15:00:** final commit, leaving two hours before the 17:00 cutoff.

Write tests inside each stage; stage 7 only widens them. Cut in the order given in SPEC §18.

## 13. Key decisions

| Decision | Why | Cost |
|---|---|---|
| Modular monolith | Least infrastructure for a CPU-bound calculation | No independent deployment |
| Standard-library engine | Every line can be explained; few dependencies | Slower loops |
| Cache contracts, not results | Reused across settlement dates and quotes | Settlement work repeats |
| Solve on log price | Relative accuracy and no underflow | An extra log-sum-exp |
| Brent | Bracketed and fast | More code than bisection |
| Processes, not threads | CPU parallelism | Startup and pickling |
| Decimal at the edges, float inside | Exact parsing and rounding, fast maths | Conversion needs tests |

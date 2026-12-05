# High-Precision Bond Pricing Engine: Specification

**Challenge:** Yubi Engineering Campus Challenge, Problem 1
**Version:** Final, revision 1 (solver stopping rule, zero discount time, cache key)
**Language:** Python 3.13

---

## 1. Problem

Given a bond's contractual terms, a settlement date and market data, return its price, accrued interest, yield and risk measures. Results must be correct under stated market conventions, deterministic, and fast enough for batch use. A separate model estimates how demand changes with price (price elasticity of demand).

The engine must handle unseen instruments, irregular schedules and invalid input without hardcoded cases.

**Principles**
- Correctness comes before speed.
- Every convention is an explicit field. Where a default exists, the response reports it.
- Anything unsupported fails with a structured error. The engine never guesses market data.
- Every correctness or performance claim has a test or a benchmark behind it.

## 2. Scope

**In scope**
- Fixed-rate and zero-coupon bonds with bullet redemption
- Annual, semiannual, quarterly and monthly coupons
- Short and long first and final stubs, end-of-month schedules
- Six day-count conventions, five business-day conventions, configurable holiday calendars
- Yield-to-price, price-to-yield and discount-curve pricing
- Duration, convexity and DV01 (yield pricing only)
- Constant-elasticity demand scenarios
- Command-line interface, batch pricing, benchmarks

**Out of scope**
Floating-rate, callable, putable, convertible, inflation-linked, amortising and mortgage-backed bonds; credit and default modelling; curve bootstrapping; curve-based risk; ex-coupon and record-date rules; FX; web dashboard; networked or distributed services.

## 3. Inputs

### 3.1 Instrument (immutable)

| Field | Required | Rule |
|---|---|---|
| `instrument_id` | yes | Non-empty string |
| `instrument_type` | yes | `FIXED_RATE` or `ZERO_COUPON` |
| `currency` | yes | Three-letter code |
| `face_value` | yes | > 0 |
| `redemption_amount` | no | > 0; default `face_value` |
| `coupon_rate` | fixed-rate | Decimal, ≥ 0 (0.08 = 8%). Absent or 0 for zero-coupon |
| `coupon_frequency` | fixed-rate | 1, 2, 4 or 12. Absent for zero-coupon |
| `coupon_amount_method` | no | `PERIODIC` (default) or `ACCRUAL` |
| `issue_date` | yes | ISO date |
| `accrual_start_date` | no | Default `issue_date`; not before it |
| `first_coupon_date` | no | Needed for a long first stub |
| `penultimate_coupon_date` | no | Needed for any final stub |
| `maturity_date` | yes | After accrual start; at most 100 years after it |
| `day_count_convention` | yes | Section 4.1 |
| `business_day_convention` | no | Default `UNADJUSTED` |
| `holiday_calendar_id` | if adjusting | Section 4.2 |
| `end_of_month` | no | Default `false` |

Unknown fields are rejected, so a misspelt optional field cannot silently take its default.

### 3.2 Valuation request

| Field | Rule |
|---|---|
| `settlement_date` | `accrual_start_date` ≤ s < `maturity_date` |
| `market` | Exactly one of `yield`, `price` or `discount_curve`, plus `snapshot_id` and `currency` |
| `price` | `{value_per_100, type: CLEAN or DIRTY}`; default `CLEAN` |
| `yield_basis` | `PERIOD` (default) or `DAY_COUNT` |
| `compounding_frequency` | 1, 2, 4 or 12. Defaults to `coupon_frequency`; required for zero-coupon |
| `evaluation_timestamp`, `max_age_seconds` | Optional staleness check; needs `market.valuation_timestamp` |
| `trace` | Default `false` |

With `PERIOD` basis on a coupon bond, `compounding_frequency` must equal `coupon_frequency`.

### 3.3 Example

```json
{
  "instrument": {
    "instrument_id": "BOND-001",
    "instrument_type": "FIXED_RATE",
    "currency": "INR",
    "face_value": 1000,
    "coupon_rate": 0.08,
    "coupon_frequency": 2,
    "issue_date": "2025-01-15",
    "maturity_date": "2030-01-15",
    "day_count_convention": "ACT_365_FIXED",
    "business_day_convention": "MODIFIED_FOLLOWING",
    "holiday_calendar_id": "SAMPLE_IN"
  },
  "settlement_date": "2026-03-10",
  "market": {"snapshot_id": "MKT-001", "currency": "INR", "yield": 0.075}
}
```

## 4. Conventions

### 4.1 Day count: α(a, b)

| Identifier | Definition |
|---|---|
| `ACT_360` | days(a, b) / 360 |
| `ACT_365_FIXED` | days(a, b) / 365 |
| `THIRTY_360_US` | [360(Y2−Y1) + 30(M2−M1) + (D2−D1)] / 360 after the US day adjustments below |
| `THIRTY_E_360` | Same formula with D1 = min(D1, 30), D2 = min(D2, 30) |
| `ACT_ACT_ISDA` | Days falling in leap years / 366 + other days / 365 |
| `ACT_ACT_ICMA` | Sum over reference periods of overlap days / (m × reference period days) |

US adjustments, applied in this order:
1. If `end_of_month` and both dates are the last day of February, D2 = 30.
2. If `end_of_month` and the first date is the last day of February, D1 = 30.
3. If D2 = 31 and D1 ≥ 30, D2 = 30.
4. If D1 = 31, D1 = 30.

Labels such as `ACT/ACT` or `30/360` without a variant are rejected. For zero-coupon bonds, ICMA reference periods use `compounding_frequency`.

### 4.2 Business days and calendars

Conventions: `UNADJUSTED`, `FOLLOWING`, `MODIFIED_FOLLOWING`, `PRECEDING`, `MODIFIED_PRECEDING`. A "modified" rule reverses direction if the adjusted date would leave the month.

A calendar is a versioned data file: id, version, weekend days, holidays and covered date range. Adjusting a date outside that range is an error. `WEEKENDS_ONLY` and `SAMPLE_IN` ship with the repository. `SAMPLE_IN` is illustrative and is not an official Indian holiday calendar.

Adjustment changes **payment dates only**. Accrual boundaries and coupon amounts stay contractual.

A settlement date within the instrument's permitted interval may be a non-business day. It is not adjusted or rejected solely for that reason. Coupon entitlement is determined by the contractual date; the payment-date conflict rule in §6 still applies.

## 5. Schedules

1. The anchor is `penultimate_coupon_date` if given, otherwise `maturity_date`.
2. Regular dates are `anchor − k × (12/m)` months. Each is computed from the anchor, not from the previous date, so days do not drift (31 → 28 → 28).
3. A day that does not exist in a month is clipped to month end. With `end_of_month` and a month-end anchor, every date is month end.
4. `first_coupon_date`, if given, must lie on this grid. Otherwise the request is rejected.
5. Without it, the first period runs from accrual start to the first grid date after it (a short stub if irregular).
6. With a penultimate date, the final period ends at maturity and may be short or long.
7. Stubs are split against **reference (quasi-coupon) periods**, made by extending the grid.

```text
CouponPeriod: accrual_start, accrual_end, adjusted_payment_date,
              reference_periods[], year_fraction
```

Invariants: periods are ordered, contiguous and non-overlapping; the first starts at accrual start; the last ends at maturity.

## 6. Cash flows and accrued interest

Let F be face value, r the annual coupon rate, m the frequency, and `[a, b]` the accrual period. Define the period fraction against reference periods Rₖ:

φ(x, y) = Σₖ α([x, y] ∩ Rₖ) / α(Rₖ)

| Method | Coupon | Accrued interest at settlement s |
|---|---|---|
| `PERIODIC` (default) | F·r/m × φ(a, b) | F·r/m × φ(a, s) |
| `ACCRUAL` | F·r × α(a, b) | F·r × α(a, s) |

Under `PERIODIC`, every regular period pays exactly F·r/m and stubs are prorated. The redemption amount is added to the final flow. Zero-coupon bonds have one flow and no accrued interest.

**Entitlement**
- A flow belongs to the buyer only if its contractual date is after s.
- A coupon due on the settlement date goes to the seller. Accrued interest is then zero.
- If the contractual date has passed but the adjusted payment date has not, the coupon still goes to the seller.
- If a preceding-type adjustment puts the payment on or before s while the contractual date is after s, the request fails with `INVALID_SETTLEMENT`. Pricing it correctly needs entitlement rules that are out of scope.

## 7. Pricing

### 7.1 Yield pricing

P_dirty = Σᵢ CFᵢ × (1 + y/m)^(−wᵢ)

Here m is `compounding_frequency`, and tᵢ is the **contractual** (unadjusted) date of flow i. Holiday adjustment does not affect yield pricing.

| `yield_basis` | wᵢ (in compounding periods) |
|---|---|
| `PERIOD` (default) | τ(tᵢ) − τ(s) |
| `DAY_COUNT` | m × α(s, tᵢ) |

τ(d) = k + α(gₖ, d) / α(gₖ, gₖ₊₁), where gₖ ≤ d < gₖ₊₁ are quasi-coupon grid dates. Each flow keeps its own wᵢ, so irregular spacing is handled. Under `ACT_ACT_ICMA` the two bases must agree, which is a test.

Supported yield domain: −0.50 ≤ y ≤ 10.0. Discounting is computed as `exp(−w × log1p(y/m))` and summed with `math.fsum`.

### 7.2 Discount-curve pricing

P_dirty = Σᵢ CFᵢ × D(pᵢ) / D(s)

- pᵢ is the **adjusted payment date**.
- Input is a curve date (≤ s) and nodes of `(date, discount_factor)`, with dates strictly increasing after the curve date and factors positive. D(curve date) = 1.
- Interpolation is linear in ln D against ACT/365F time.
- Dates beyond the last node are rejected. There is no extrapolation.
- Factors above 1 are allowed (negative rates).
- Yield and risk fields are returned as `null`.

Curve pricing and yield pricing are separate strategies over the same cash flows.

### 7.3 Clean price

P_clean = P_dirty − AI. Both money amounts (for `face_value`) and per-100-face values are returned.

## 8. Yield solver

Solve g(y) = ln P(y) − ln P_target = 0 (dirty, per 100) with Brent's method, implemented in the project. ln P(y) is computed as a log-sum-exp, so very small prices do not underflow.

| Item | Value |
|---|---|
| Bracket | [−0.50, 10.0]. Price does not need bracket expansion within the yield domain |
| Stop | Bracket width ≤ 1e-12, or g exactly zero |
| Accept | \|g\| ≤ 1e-9 (relative price error) |
| Iteration limit | 100 |
| Target outside P(10.0) to P(−0.50) | `INVALID_YIELD_DOMAIN` |
| Every flow has zero discount time | `INVALID_SETTLEMENT`: price does not depend on yield |
| Limit reached or residual not accepted | `SOLVER_NON_CONVERGENCE`, no yield returned |

The result reports `yield`, `iterations`, `residual` and `solver_method`.

The stop rule is on yield, and acceptance is relative. An absolute price test accepts wrong yields when the price is tiny.

Zero discount time can occur under 30/360: from 30 January to 31 January the year fraction is 0.

## 9. Risk (yield pricing only)

With PVᵢ the present value of flow i and P the dirty price:

| Measure | Formula |
|---|---|
| Macaulay duration (years) | Σ (wᵢ/m) PVᵢ / P |
| Modified duration | Macaulay / (1 + y/m) |
| Convexity (years²) | Σ PVᵢ wᵢ(wᵢ+1) / [m² (1 + y/m)² P] |
| DV01 | Modified × P × 0.0001 |

DV01 is reported as a positive number: the approximate fall in dirty value, for `face_value`, when yield rises by 1 bp. `dv01_per_100` is also returned.

## 10. Demand elasticity

A separate module that never feeds into valuation.

Q(P) = Q₀ × (P/P₀)^(−ε)

Inputs: `reference_price` P₀ > 0, `reference_quantity` Q₀ ≥ 0, `proposed_price` P > 0, `elasticity` ε ≥ 0, all finite.

Outputs: estimated quantity, percentage change in price and in demand, scenario revenue P·Q, and slope dQ/dP = −ε·Q/P.

ε is supplied by the user. The result is a scenario estimate, not a demand forecast.

## 11. Precision and output

- JSON numbers are parsed as `Decimal`, validated, then converted to IEEE 754 doubles for calculation.
- Nothing is rounded during calculation.
- Output rounding is half-even: money to 2 places, per-100 values to 10, yield to 12, risk measures to 10.
- Clean is computed from the rounded dirty and rounded accrued values, so `dirty = clean + accrued` holds exactly in output.
- NaN or infinity never appears in a successful response.

**Response fields:** `instrument_id`, `settlement_date`, `market_snapshot_id`, `pricing_method`, `clean_price`, `dirty_price`, `accrued_interest`, `clean_price_per_100`, `dirty_price_per_100`, `yield_to_maturity`, `macaulay_duration`, `modified_duration`, `convexity`, `dv01`, `dv01_per_100`, `remaining_cash_flows`, `conventions_used` (including defaults applied and calendar version), `solver` (price-to-yield only), `pricing_trace` (only if requested: dates, amounts, wᵢ or D, present values).

## 12. Errors

| Code | Meaning |
|---|---|
| `INVALID_REQUEST` | Malformed JSON, missing or unknown field |
| `INVALID_INSTRUMENT` | Inconsistent terms or off-grid schedule dates |
| `UNSUPPORTED_INSTRUMENT` | Type outside scope |
| `UNSUPPORTED_CONVENTION` | Unknown or ambiguous convention |
| `CALENDAR_ERROR` | Unknown calendar or date outside coverage |
| `INVALID_SETTLEMENT` | Outside the supported interval or entitlement window |
| `INVALID_MARKET_DATA` | Missing, non-finite, wrong currency or insufficient curve |
| `STALE_MARKET_DATA` | Snapshot older than `max_age_seconds` |
| `INVALID_YIELD_DOMAIN` | Yield, or implied yield, outside the domain |
| `SOLVER_NON_CONVERGENCE` | Solver failed |
| `NUMERICAL_OVERFLOW` | Result exceeds floating-point range |
| `INVALID_DEMAND_INPUT` | Bad elasticity scenario |

Errors carry `code`, `message` and `field`. In a batch, one bad record produces one error row and the rest are still priced.

## 13. Architecture

```text
request → validation → domain objects → calendar + day count
        → schedule → cash flows ─┬→ yield pricing → solver, risk
                                 └→ curve pricing
        → response                 demand (independent)
```

- The core uses only the standard library and does no I/O. The CLI and batch layers wrap it.
- Domain objects are frozen dataclasses.
- Pricing never reads the system clock or mutable global state.

**Determinism.** The same request, calendar version and container image give byte-identical result JSON. Timing data is kept outside results. Cross-platform bit equality is not claimed.

**Concurrency.** Batch pricing uses a process pool, because the work is CPU-bound and threads share the interpreter lock. Each worker has its own cache, so nothing is shared or locked. Output order matches input order, and worker count is configurable.

**Caching.** Schedules and cash flows go in a bounded LRU cache keyed by every instrument term, the reference-grid frequency (which for zero-coupon bonds comes from the request) and a digest of the calendar contents. The key does not use `instrument_id` alone.

**CLI**

| Command | Purpose |
|---|---|
| `price` | Price one request |
| `yield` | Solve yield from price |
| `batch` | JSON Lines in, JSON Lines out |
| `demand` | Elasticity scenario |
| `demo` | End-to-end sample run |
| `benchmark` | Run the workloads |

## 14. Invariants

| ID | Invariant | Check |
|---|---|---|
| INV-01 | Identical inputs give identical output | Repeated runs |
| INV-02 | Dirty = clean + accrued | Property |
| INV-03 | Price strictly falls as yield rises (steps ≥ 1e-6), if any flow has positive discount time | Property |
| INV-04 | Final principal equals redemption amount | Property |
| INV-05 | Zero-coupon bonds have no coupon flows | Property |
| INV-06 | Accrual periods are contiguous and non-overlapping | Property |
| INV-07 | Payment dates obey the business-day rule | Property |
| INV-08 | Price → yield → price is within tolerance | Property |
| INV-09 | No NaN or infinity in successful results | Fuzz |
| INV-10 | Sequential and parallel results are identical | Concurrency |
| INV-11 | Analytical risk matches finite differences | Property |
| INV-12 | Elasticity never changes bond prices | Unit |
| INV-13 | Invalid input never returns success | Adversarial |
| INV-14 | One request uses one market snapshot | Immutability test |
| INV-15 | Scaling face and redemption scales unrounded price | Metamorphic |
| INV-16 | Both yield bases agree under `ACT_ACT_ICMA` | Property |

## 15. Testing

- **Unit:** each day count, business-day rule, schedule shape, cash-flow method, solver and risk formula.
- **Golden:** the sample bond (below).
- **Reference:** QuantLib with matched conventions, in tests only. Every mismatch is explained as a bug or a documented convention difference.
- **High precision:** a `decimal` reference pricer checks the floating-point path.
- **Property:** Hypothesis with fixed seeds, covering dates, rates, frequencies, stubs, calendars and yields.
- **Adversarial:** leap days, February month ends, holiday runs, settlement on coupon dates, one day to maturity, 100-year bonds, zero and negative yields, yield-domain edges, off-grid dates, non-finite input, more unique instruments than the cache holds.

**Golden values:** sample request in 3.3. Face 1000; per-100 prices.

| Measure | Value |
|---|---:|
| Dirty price per 100 | 102.8238519870 |
| Accrued interest per 100 | 1.1933701657 |
| Clean price per 100 | 101.6304818213 |
| Macaulay duration | 3.3567779048 |
| Modified duration | 3.2354485829 |
| Convexity | 12.9729420689 |
| DV01 (money) | 0.3326812862 |

Variants: `DAY_COUNT` basis gives clean 101.6076792761; `ACCRUAL` coupons give clean 101.6545628554.

These came from a standalone script implementing the formulas above, with duration and convexity checked by finite differences. The regular sample clean price, accrued interest, Macaulay and modified duration, and convexity have also been checked against QuantLib 1.44 with a matching `ActualActual(ISMA, schedule)` coupon convention. The `ACCRUAL`/`DAY_COUNT` sample has been checked against QuantLib for all six supported day counts. The `PERIODIC`/`DAY_COUNT` and `ACCRUAL`/`PERIOD` variants have not been directly checked against QuantLib; see `docs/decisions.md` for the comparison limits.

**Tolerances**

| Measure | Tolerance |
|---|---|
| Price per 100 vs reference | 1e-6 absolute |
| Price round trip per 100 | The solver acceptance rule |
| Yield round trip | 1e-10, where price per 100 × modified duration ≥ 1 |
| Duration vs reference | 1e-6 absolute |
| Duration vs finite difference | 1e-6 relative |
| Convexity vs finite difference | 1e-4 relative |

## 16. Performance

Targets, not results:

| Metric | Target |
|---|---|
| Single yield pricing with risk, ≤ 60 flows, no I/O | p95 < 1 ms |
| Warm repricing, 10-year semiannual, one process | ≥ 10,000 per second |
| `make run` from a clean clone | < 3 minutes |

Workloads: cold pricing, warm repricing, yield solving, sequential vs parallel, and an adversarial mix, at 1k, 10k and 100k instruments (1M warm valuations if time allows).

Report valuations per second, p50/p95/p99 latency, peak memory, cache hit rate, parallel speed-up and solver iterations. Record CPU, cores, RAM, OS, Python version, workers, seed, warm-up and repetitions. Compare against an uncached sequential baseline.

Profile before optimising. NumPy is added only if the profile justifies it and results still pass every tolerance.

**At 10× scale**, expected limits are interpreter overhead, process serialisation, JSON parsing and cache memory. Candidate fixes are larger task chunks, streaming input, array-based cash flows and compiling the discounting loop. These are hypotheses until profiled.

## 17. Repository and submission

```text
<repo>/
├── README.md  SPEC.md  SUBMISSION.md
├── Dockerfile  Makefile  pyproject.toml  uv.lock
├── src/bondengine/
│   ├── domain/  conventions/  schedules/  cashflows/
│   ├── pricing/  solvers/  risk/  demand/
│   └── batch/  cli/
├── tests/        unit/ property/ reference/ adversarial/ concurrency/
├── benchmarks/
└── data/         calendars/ samples/
```

- `make run` builds the image and runs `demo`. `make test` and `make benchmark` run the rest.
- The base image is pinned by digest and dependencies by lockfile.
- `SUBMISSION.md` follows the organisers' template, at most 800 words, including the AI assistance log with at least one real AI error, its diagnosis and fix. Record these as they happen.
- Freeze before Sunday 5:00 PM IST and push nothing afterwards.

## 18. Build order

Each stage ends with passing tests and a commit.

| Stage | Content | Hours |
|---|---|---:|
| 1 | Skeleton, Docker, lockfile, `make` targets | 2 |
| 2 | Day counts, calendars, business-day rules | 4 |
| 3 | Regular schedules, cash flows, accrued interest | 4 |
| 4 | Yield pricing, solver, risk, golden tests, CLI | 5 |
| 5 | Stubs and end-of-month | 4 |
| 6 | Curve pricing, demand | 3 |
| 7 | QuantLib, property and adversarial tests | 5 |
| 8 | Batch, cache, benchmarks | 4 |
| 9 | README, SUBMISSION.md, clean-clone check | 3 |
| | **Total** | **34** |

If time runs short, cut in this order: 1M benchmark, cache tuning, parallelism, curve pricing. Correctness tests, `make run` and `SUBMISSION.md` are never cut. Anything cut is removed from the claims and listed as a limitation.

## 19. Done when

1. Every in-scope item in section 2 works, or is listed as a limitation.
2. All invariants in section 14 pass for the delivered features.
3. Reference comparisons meet tolerance, with differences documented.
4. `make run` succeeds from a clean clone within 3 minutes.
5. Benchmarks are measured and reported with their environment.
6. `SUBMISSION.md` meets the template and word limit.

## 20. To confirm with the campus coordinator

1. The repository name appears as `yubi-challenge-/` in the guidelines. What suffix is expected?
2. A file cannot contain the hash of its own commit. Is the last code commit's SHA acceptable inside `SUBMISSION.md`, with the final SHA sent through the submission channel?

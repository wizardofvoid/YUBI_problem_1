# Bond Pricing Engine: Implementation Plan

**Problem:** Yubi Engineering Campus Challenge, Problem 1 (High-Precision Bond Pricing Engine).
**Builder:** an AI coding agent. **Reviewer and owner:** the candidate.
**Behaviour:** `SPEC.md`. **Design:** `ARCHITECTURE.md`. **Decisions:** `docs/decisions.md`.
This plan replaces the build order in SPEC section 18 and ARCHITECTURE section 12.

**Deadline:** the form closes **Sunday 6 Dec 2026, 2:00 PM**. The challenge PDF says 5:00 PM IST. Treat the earlier time as binding. Nothing is pushed after the submitted commit.

---

## 1. Approach

Build a thin path from input to output first, then widen it. After Phase 1, `make run` always works. After Phase 0, CI proves a fresh clone builds and runs.

```text
P0 skeleton + CI -> P1 first price -> P2 yield + risk + demand -> P3 independent oracle + baseline benchmark
-> P4 day counts -> P5 calendars -> P6 zero / stubs / end of month -> P7 curve
-> P8 profile-led performance -> P9 evidence + fuzzing -> P10 freeze and submit
```

**Submittable minimum: end of P3.** Every later phase adds to a verified engine. Tag each green phase (`p3-green`, `p4-green`, and so on). Any tag is a valid fallback submission, and `main` is always green.

## 2. Rules for the agent

Give these to the agent at the start of every session.

1. Read `SPEC.md` and `ARCHITECTURE.md` first. Do one phase on one branch. Do not start the next phase.
2. Write the acceptance tests first, run them and see them fail, then implement.
3. **Golden files are human-owned.** `tests/golden/` has a `GOLDEN.sha256` that only the owner updates, and CI fails if they disagree. The agent never changes an expected value or loosens a tolerance. It stops and reports the mismatch.
4. Never skip, delete or weaken a test.
5. No special cases for sample data, instrument IDs or known dates.
6. The engine uses the standard library only. This is a recorded decision: it caps throughput, and the 10x remediation (a vectorised kernel) is described in SUBMISSION section 7 rather than built. QuantLib appears only under `tests/reference/`.
7. A feature that is not built yet is **rejected with a structured error**, never silently ignored.
8. **Every loop is bounded by validated input.** Cap flows per bond, maturity span and batch row size, each with its own error code.
9. **Determinism.** Use a local `decimal` context with explicit precision, never the global one. Do not call `now()`. Do not depend on dict or set order, locale or time zone.
10. If the spec does not answer a question, ask. Do not invent a convention.
11. Finish with: files changed, the commands run with their real output, and anything unfinished. Record any deviation or trade-off in `docs/decisions.md`.
12. Commit only when the phase gate passes.

Expected values with more decimals than SPEC section 11 prints are unrounded module results. Test them on the function, not on CLI output.

**Prompt for each phase**

> Implement Phase N of IMPLEMENTATION_PLAN.md, following the rules in section 2. List your intended files and tests first. Stop at the phase gate and show the real test output.

## 3. Your review after every phase

- Run `make test` and `make run` yourself.
- Check that `GOLDEN.sha256` is untouched.
- Read the test diff before the code diff. Look for changed numbers, skips and wide tolerances.
- Run one input the agent has not seen.
- Answer the phase's **Explain** questions without help. The defense tests you, not the agent.
- Add an entry to `docs/decisions.md` for every trade-off. These feed SUBMISSION sections 2 and 7.
- Log every AI mistake in `docs/ai_assistance_log.md` the same day: what was wrong, how you found it, the fix. Only real entries go in SUBMISSION section 8. Invented entries are easy to expose in a live defense.

---

## Phase 0: Skeleton, CI and reproducibility

**Build**
- Inspect the existing skeleton and report what actually works.
- Dockerfile with the base image pinned by **multi-arch index digest** (not a single-architecture digest), `uv sync --frozen`, runtime and test stages, and a default `CMD` that runs the demo. Both `docker build && docker run` and `make run` work.
- `pyproject.toml` and `uv.lock`. Confirm every pin, QuantLib included, has wheels for your Python version on both x86-64 and arm64.
- Makefile targets: `run`, `test`, `benchmark` (may report "not implemented"), `wordcount` (fails if `SUBMISSION.md` exceeds 720 words, leaving margin under the 800 limit).
- `errors.py` with `BondError`; exit codes 0 (success), 2 (rejected input) and 1 (internal failure); CLI entry point.
- GitHub Actions: fresh clone, no-cache Docker build, `make test`, and print the cold build-and-run time.
- Stubs for `README.md`, `SUBMISSION.md` (the organisers' template headings), `docs/decisions.md` and `docs/ai_assistance_log.md`. Add `SPEC.md`, `ARCHITECTURE.md` and `tests/golden/GOLDEN.sha256`.

**Gate:** CI is green on the skeleton. From a fresh clone, `make run` and `make test` succeed, and an unknown command exits non-zero.

## Phase 1: First price, end to end

One regular fixed-rate bond: `ACT_365_FIXED`, `UNADJUSTED`, `PERIODIC` coupons, `PERIOD` basis, yield input.

**Build:** minimal models and strict parsing; month arithmetic and grid; periods, flows, entitlement, accrued; yield pricing; serialization; `price` and `demo` commands.

**Accept:** use the SPEC section 3.3 request with `business_day_convention` set to `UNADJUSTED`.

| Case | Expected |
|---|---|
| Dirty / accrued / clean per 100 | 102.8238519870 / 1.1933701657 / 101.6304818213 |
| Yield 0 | Clean 130.8066298343 |
| Settle 2026-07-15 | Accrued 0; 7 flows remain |
| Settle on maturity | `INVALID_SETTLEMENT` |
| Anchor 2026-08-31, semiannual, going back | 2026-02-28, 2025-08-31, 2025-02-28 |
| Duplicate key, unknown field, boolean as number, NaN | Structured error, no result |
| Any option not yet built | Structured error |

Also:
- `dirty = clean + accrued` exactly in output.
- A value near 1e30 serialises.
- The same input gives byte-identical output under different `PYTHONHASHSEED` and `TZ` values.
- A bond with an absurd number of flows (for example a 1000-year monthly bond) is rejected with a bounding error, not computed.

**Gate:** `make run` prints the sample result and one rejected request.
**Explain:** Why is the first coupon time a fraction? Why compute grid dates from the anchor?

## Phase 2: Yield solver, risk and demand

**Build:** Brent on log price; risk measures; `yield` command; the demand module and `demand` command.

**Accept: yield and risk**

| Case | Expected |
|---|---|
| Sample risk | Macaulay 3.3567779048, modified 3.2354485829, convexity 12.9729420689 |
| Sample DV01 (money) | 0.3326812862 |
| Clean 101.6304818213 -> yield | 0.075 within 1e-10 |
| Solver kernel: 100-year monthly zero priced at y = 9.9 | Solves back to 9.9 within 1e-9 |
| Target outside the domain prices | `INVALID_YIELD_DOMAIN` |
| Forced iteration limit | `SOLVER_NON_CONVERGENCE`, no yield |

**Accept: demand** (pure function, independent of bond valuation)

| Case | Expected |
|---|---|
| P0 100, Q0 1000, P 102, elasticity 1.5: quantity | 970.732885271249 |
| Same: demand change % | -2.926711472875 |
| Same: slope | -14.275483606930 |
| Q0 = 0 | Quantity 0; percentage change still defined |

Also:
- Analytical duration and convexity against finite differences at SPEC section 15 tolerances.
- Demand cannot change a bond price (INV-12).
- `demo` shows a demand example.

The 100-year case is a kernel test because its price rounds to zero in formatted output.

**Gate:** round trips pass across a spread of maturities, coupons and yields.
**Explain:** Why solve on log price? What does DV01 measure? Why is elasticity separate from valuation?

## Phase 3: Independent verification and baseline benchmark

Do this before adding conventions, so errors do not spread.

**Build**
- A `decimal` reference pricer written from the spec formulas, **not importing engine code**.
- QuantLib 1.44 tests under `tests/reference/`.
- First property tests with fixed seeds.
- A baseline benchmark harness: kernel, single request and batch loop, each with p50, p95 and p99, plus environment and seed, saved under `benchmarks/results/`.

**Accept**
- QuantLib reproduces the sample price, accrued, duration and convexity within SPEC section 15 tolerances. Use `ActualActual(ISMA, schedule)` for the equal-coupon `PERIOD` case.
- The decimal pricer agrees on randomly generated regular bonds.
- INV-02, 03, 04 and 06 pass as property tests.
- **Before writing any documentation about it,** run QuantLib's 30/360 US on the end-of-February case from Phase 4, and paste the real output into `docs/decisions.md`.
- Update the "not yet checked against QuantLib" note in SPEC section 15 to say exactly which cases are checked.

**Gate (submittable, tag `p3-green`):** no unexplained difference; README run commands filled in; first draft of `SUBMISSION.md` and of the AI log.
**Explain:** Why is a second implementation by the same author only partial evidence?

## Phase 4: All coupon and day-count conventions

**Build:** five remaining day counts, `ACCRUAL` coupons, `DAY_COUNT` basis.

**Accept: year fractions**

| From -> to | ACT/360 | ACT/365F | 30/360 US¹ | 30E/360 | ACT/ACT ISDA |
|---|---:|---:|---:|---:|---:|
| 2024-01-15 -> 2024-07-15 | 0.505555555556 | 0.498630136986 | 0.5 | 0.5 | 0.497267759563 |
| 2023-11-15 -> 2024-05-15 | 0.505555555556 | 0.498630136986 | 0.5 | 0.5 | 0.497619582304 |
| 2026-01-30 -> 2026-01-31 | 0.002777777778 | 0.002739726027 | 0 | 0 | 0.002739726027 |
| 2026-02-28 -> 2026-08-31 | 0.511111111111 | 0.504109589041 | see below | 0.505555555556 | 0.504109589041 |

¹ For the last row the spec gives **0.508333333333** with `end_of_month` false and **0.5** with it true. Compare with the QuantLib output captured in Phase 3, and document any difference in `docs/decisions.md`. Do not change the engine to match QuantLib without a recorded decision.

**Accept: sample variants (clean per 100)**

| Coupon / basis | Expected |
|---|---:|
| `PERIODIC` / `DAY_COUNT` | 101.6076792761 |
| `ACCRUAL` / `PERIOD` | 101.6545628554 |
| `ACCRUAL` / `DAY_COUNT` | 101.6317264312 |

Also:
- `ACT_ACT_ICMA`: both yield bases agree, with compounding equal to coupon frequency (INV-16).
- Zero discount time: `THIRTY_360_US`, maturity 2026-01-31, settle 2026-01-30, price input -> `INVALID_SETTLEMENT`.
- Property: discount times are never negative or decreasing.
- `ACT/ACT` and `30/360` without a variant are rejected.
- QuantLib comparisons for each day count.

**Gate:** table, QuantLib comparisons and all earlier tests pass.
**Explain:** How do 30/360 US and 30E/360 differ? Why can price stop depending on yield?

## Phase 5: Calendars and business days

**Decision required before starting:** a settlement date that is not a business day. Decide whether it is rejected or whether entitlement follows the contractual date, write the decision in the spec and `docs/decisions.md`, and test it. The case "coupon 2028-01-15, following, settle 2028-01-16" has a weekend settlement date, so it depends on this decision. Verify each case's weekday before freezing the golden values.

**Build:** calendar files with coverage and digest; five adjustment rules; `SAMPLE_IN`, `WEEKENDS_ONLY`.

**Accept** (weekends-only calendar)

| Case | Expected |
|---|---|
| 2026-05-30, following | 2026-06-01 |
| 2026-05-30, modified following | 2026-05-29 |
| 2026-08-01, preceding | 2026-07-31 |
| 2026-08-01, modified preceding | 2026-08-03 |
| Date outside coverage | `CALENDAR_ERROR` |
| Coupon 2028-01-15, preceding, settle 2028-01-14 | `INVALID_SETTLEMENT` |
| Coupon 2028-01-15, following, settle 2028-01-16 | That coupon belongs to the seller |

Also: the original SPEC section 3.3 request now runs with the same golden prices, because yield pricing uses contractual dates.

**Gate:** INV-07 passes.
**Explain:** Which date drives accrual, entitlement, yield discounting and curve discounting?

## Phase 6: Zero-coupon bonds, stubs, end of month

**Build:** zero-coupon contracts; short and long first and final periods; `end_of_month`.

**Accept** (face 1000, 8% semiannual, grid on 15 January and 15 July)

| Case | Expected |
|---|---|
| Short first: accrual 2026-03-01 | First coupon 30.055248618785 |
| Long first: accrual 2025-11-01, first coupon 2026-07-15 | First coupon 56.304347826087 |
| Zero: settle 2026-03-10, mature 2031-03-10, 7% semiannual | 70.8918813710 per 100 |
| Off-grid first coupon | `INVALID_INSTRUMENT` |
| Zero without compounding frequency | Error |

Also: QuantLib comparisons for short and long final stubs and end-of-month schedules; INV-05 and INV-06.

**Gate:** every schedule shape has a reference comparison or a hand-worked test.
**Explain:** What is a reference period, and why do long stubs need more than one?

## Phase 7: Discount curve

**Build:** log-linear curve pricing.

**Accept**

| Case | Expected |
|---|---|
| Curve date 2026-03-10, node 2027-03-10 = 0.93; D(2026-09-10) | 0.964077510866 |
| Payment beyond last node | `INVALID_MARKET_DATA` |

Also: factors above 1 are accepted; curve results have null yield and risk; settlement after the curve date normalises correctly.

**Gate:** both pricing paths appear in `demo`.
**Explain:** Why interpolate log discount factors?

## Phase 8: Profile-led performance

Do not build anything in this phase before profiling.

**Build**
1. Profile the Phase 3 baseline. Record the top three costs in `docs/decisions.md`.
2. Build only what the profile justifies. The likely order is schedule caching, then a streaming single-process batch, then a spawn-based process pool.
3. Cache: bounded LRU keyed on instrument terms, grid frequency and calendar digest.
4. Batch: JSON Lines with a spawn process pool and a window of at most 2 x workers chunks.

**Accept** (for whatever is built)
- Cached and uncached results are byte-identical.
- Zero-coupon bond at frequencies 2 then 4 through one cache gives the uncached results.
- Editing a calendar without changing its version causes a cache miss.
- 1 and 4 workers give byte-identical output in input order (INV-10).
- One bad row produces one error row.
- With a counting input generator, the first result appears before the input is exhausted.
- A killed worker ends the run with exit 1.
- Before-and-after numbers exist for every optimisation, with no test changes.

**Gate:** 10,000 mixed rows complete.
**Explain:** Why not `executor.map`? Why processes rather than threads?

## Phase 9: Evidence and fuzzing

**Build:** wider property and adversarial suites; fuzz harness; mutation check; final benchmark suite for SPEC section 16.

**Accept**
- INV-01 to INV-16 each have a named test.
- **Fuzz harness the agent did not see:** random and mutated JSON (missing fields, extreme values, huge counts). It asserts that the exit code is 0, 1 or 2, that no traceback appears, and that each request finishes under a time cap.
- **Mutation check:** plant five deliberate bugs (an off-by-one day count, swapped following and preceding, a dropped accrual term, and so on) and confirm each makes a test fail. Keep the list for the defense.
- Benchmarks separate kernel, single request, warm repricing, yield solving and parallel batch, and are produced by `make benchmark`.
- Results record the environment and seed. Missed targets are reported as missed.

**Gate:** every number you plan to quote comes from a saved run.
**Explain:** What is the bottleneck, and what would you change at 10x load?

## Phase 10: Freeze and submit

1. **README:** one command (`make run`, plus the equivalent `docker run`), other commands, limitations.
2. **SUBMISSION.md:** the organisers' template, at most 800 words including the AI log, delivered features only. "User Interface Design" covers the CLI and its error format. Section 7 names the 10x bottleneck and the remediation. Run `make wordcount`.
3. **Resolve the circular SHA.** `SUBMISSION.md` states the **last code commit** SHA. Make one final **docs-only** commit, and submit that commit's SHA. Check with `git diff <code-sha> <final-sha> --stat` that only docs changed, and say so in `SUBMISSION.md`.
4. **Fresh-clone verification:** clone the public URL (check it in an incognito window), build with no Docker cache, run `make run` (under 3 minutes cold), then `make test` and `make benchmark`.
5. **Submit** the form, and send the coordinator the name, roll number, problem title, repository link and commit SHA. Keep a screenshot of the form receipt.
6. **Push nothing afterwards.**

**Gate:** the submitted SHA is the commit you verified.

---

## 4. Defense preparation (code frozen; use a scratch branch)

- Add a new day-count convention live.
- Switch the compounding basis.
- Add a new calendar.
- Change a coupon frequency and explain what moves.
- Explain why `Decimal` rather than float, why Brent rather than Newton, and what breaks first at 10x load.
- Walk through the mutation list, with every quoted number and its benchmark file at hand.

## 5. If scope must shrink

Drop in this order: parallel pool, cache tuning, curve pricing, benchmark scale. Never drop validation, tests, CI, `make run`, the benchmark itself, demand, the AI log or the submission report. Remove dropped features from the demo and claims, reject their inputs with a structured error, and list them as limitations.

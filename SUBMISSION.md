# Problem 1 — High-Precision Bond Pricing Engine

Candidate Name: Ayush Saraf
Institution & Roll Identifier: VIT Vellore | 23BCE0542
GitHub Repository Link: https://github.com/wizardofvoid/YUBI_problem_1
Target Commit Hash (last code commit): 1f0e4e815c889ae40feb8164837536bd3c186bb2

## 1. Problem Definition

Build a deterministic bond valuation engine handling term-sheet conventions, cash-flow schedules, market data, and a separate demand scenario. Identical requests must return identical finite results; invalid inputs must fail explicitly.

## 2. Solution Approach with Use Case

The user supplies instrument terms, settlement, and yield, price, or a discount curve. The engine validates them, generates coupon and principal flows, adjusts payment dates, calculates accrued interest, and returns clean and dirty prices. A Brent solver inverts price quotes; yield pricing returns duration, convexity, and DV01. A separate command estimates demand elasticity. Supported bonds are fixed-rate or zero-coupon, with regular or stub periods, six day-count conventions, two coupon methods, two yield bases, and versioned calendars.

## 3. User Interface Design

`make run` builds the pinned runtime container and emits JSON results for yield, curve, and rejected sample requests. The CLI also accepts individual `price`, `yield`, and `demand` requests. `batch` reads bounded UTF-8 JSON Lines, emits one numbered result or structured error per row, preserves order with one or four workers, and continues after bad rows. Exit codes distinguish completed batches, invalid single requests, and unexpected failures.

## 4. System Architecture & Technical Approach

Python modules separate parsing, schedules, day counts, calendars, curve pricing, yield solving, demand, service, and batch execution. Dirty price is the sum of buyer-owned cash flows discounted from settlement; clean price subtracts accrued interest. Curve factors are interpolated linearly in log space and never extrapolated. The yield solver works on log price to avoid underflow, while monetary rounding happens only at output. An immutable contractual cash-flow object is cached in a bounded per-process LRU; settlement-dependent work remains uncached. Spawned processes avoid the interpreter lock for CPU-heavy batches, with a bounded pending-chunk window. Production uses the standard library and a digest-pinned Python image; QuantLib 1.44 and Hypothesis are pinned test dependencies.

## 5. Invariants, Concurrency & Edge Conditions

The 16 invariants cover price reconciliation, monotonicity, principal conservation, coupon continuity, round trips, finiteness, snapshot isolation, scaling, and ordered parallel equivalence. Tests target leap dates, stubs, calendar coverage, extreme yields, overflow, malformed UTF-8, and oversized rows. A Decimal oracle and QuantLib comparisons check independent numeric behavior. All 89 Docker tests passed. A 104-case fuzz run required expected exit codes and finite successful output; five deliberate mutations each failed a previously passing test.

## 6. Empirical Benchmarks & Performance Metrics

On Windows 11, Python 3.13.12 and 16 logical cores, the refreshed Phase 9 10-year warm repricing run reached 6,307/s against the 10,000/s target. Single-request p95 was 0.347 ms. In paired runs of 100,000 mixed rows, median time was 12.332 s with one worker and 4.269 s with four, with identical hashes. The rows include 66,667 successful valuations and 33,333 expected rejections. These host results exclude Docker build time and are not capacity guarantees; raw samples and methods are in `benchmarks/results/phase9-*.json`.

## 7. Trade-Off Analysis & Scalability Limits

Profiling identified repeated schedule construction, which the LRU removes for recurring instruments at the cost of memory. Parsing, output rounding, and settlement work remain per request. Four processes help the 100,000-row mix but lose at 1,000 rows due to startup and serialization. At 10× load, profile a representative portfolio, then tune chunk size and cache capacity; array-based cash flows or a compiled discount loop are candidates only if discounting becomes dominant. Curve extrapolation, curve risk measures, and floating-rate or callable bonds remain unsupported.

## 8. AI Assistance Audit Log

OpenAI Codex and CodeRabbit assisted with implementation and review. An early generated discount exponent counted periods from issue rather than settlement, producing a dirty price of 768.95 for a near-par sample. The sample run exposed it; the formula was rebased at settlement and checked by a golden regression and QuantLib. CodeRabbit later identified a midpoint-only solver mislabeled Brent; safeguarded interpolation and yield round-trip tests corrected it. During Phase 9, an AI-drafted mutation harness initially counted setup errors as kills; the harness was changed to require an unmodified passing baseline followed by an assertion failure. The fuller audit is in `docs/ai_assistance_log.md`.

The hash above identifies the final code commit. The separately submitted SHA identifies the final documentation-only commit containing this report.

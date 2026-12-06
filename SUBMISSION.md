# Problem 1 — High-Precision Bond Pricing Engine

Candidate Name: **TODO — candidate to provide**  
Institution & Roll Identifier: **TODO — candidate to provide**  
GitHub Repository Link: **TODO — after publication**  
Target Commit Hash: **TODO — after code freeze**

## 1. Problem Definition

Build a deterministic, high-throughput bond valuation engine that handles financial conventions, cash-flow schedules, market data, and a separate demand elasticity scenario.

## 2. Solution Approach with Use Case

The current engine handles fixed-rate bonds with regular and stub periods, zero-coupon bonds, end-of-month schedules, six day-count conventions, two coupon amount methods, two yield bases, and five business-day rules using versioned calendars. It validates inputs, builds cash flows, prices from yield or a log-linear discount curve, solves yield from price with Brent's method, computes risk measures for yield pricing, and estimates a separate demand scenario. Batch processing and broader instruments remain planned.

## 3. User Interface Design

A command-line demo emits JSON from sample requests. `service.value` accepts individual bond valuation and yield-solving requests. The `batch` command streams ordered JSON Lines results with optional spawned workers. Demand scenarios use the CLI `demand` command or `demand.estimate` directly. The benchmark command measures kernel, cache, and mixed batch paths.

## 4. System Architecture & Technical Approach

The modular Python engine separates parsing, pricing, risk calculations, demand scenarios, service handling, and CLI serialization. Production code uses Python's standard library and a pinned container base. QuantLib 1.44 and Hypothesis are confined to the test image.

## 5. Invariants, Concurrency & Edge Conditions

Tests cover the 16 named invariants, including ordered identical output from one and four workers. A Decimal pricer and QuantLib provide independent price checks. A 104-case black-box JSON fuzz run completed under a three-second per-request cap without a traceback; five isolated source mutations were caught by existing tests.

## 6. Empirical Benchmarks & Performance Metrics

On Windows 11, Python 3.13.12 and 16 logical cores, the saved Phase 9 10-year warm repricing run reached 4,883/s against the 10,000/s target. Single-request p95 was 0.821 ms. In paired runs of 100,000 mixed rows, median time was 16.618 s with one worker and 8.772 s with four, with identical hashes. The rows include 66,667 successful valuations and 33,333 expected rejections. These host results exclude Docker build time and are not capacity guarantees; raw samples and methods are in `benchmarks/results/phase9-*.json`.

## 7. Trade-Off Analysis & Scalability Limits

Profiling identified repeated schedule work; the bounded cache removes that work for repeated contracts. Parsing, output rounding and settlement-specific pricing remain per request. Four processes improve the 100,000-row workload but add startup cost at 1,000 rows. At 10× load, profile a representative portfolio, tune batch chunking and cache capacity, then consider array-based cash flows or a compiled discount loop if discounting dominates.

## 8. AI Assistance Audit Log

AI assistance was used to interpret the brief and implement the engine. The first generated discount exponent counted periods from issue instead of settlement, making the sample dirty price 768.95 for a near-par bond. A local run exposed the mistake; the exponent now subtracts the settlement position on the coupon grid and a numeric regression test checks it. Later reviews identified a midpoint-only solver mislabeled Brent and numeric overflow/rounding errors; these were corrected and tested. The Phase 3 sample clean price and risk measures were checked against QuantLib 1.44. See `docs/ai_assistance_log.md` for the audit draft. **TODO:** Candidate to confirm all AI tools and exact models used.

This is a draft, not a ready submission. Complete the candidate details, implementation evidence, benchmarks, and audit log before the deadline.

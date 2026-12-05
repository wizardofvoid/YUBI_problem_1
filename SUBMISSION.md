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

Tests cover deterministic output, clean/dirty/accrued reconciliation, monotonic price with yield, final principal, contiguous regular and stub periods, zero-coupon flows, input rejection, day-count edge cases, discount-time ordering, yield round trips, calendar coverage, business-day adjustment, and contractual-date entitlement. An independent Decimal pricer checks randomly generated regular bonds. QuantLib checks the sample's clean price, accrued interest, Macaulay and modified duration, convexity, accrual/day-count prices across all six day counts, short and long final stubs, end-of-month schedules, and the zero-coupon example. Concurrency tests remain planned.

## 6. Empirical Benchmarks & Performance Metrics

On a Windows 11 host with Python 3.13.12 and 16 logical cores, the saved Phase 3 baseline is in `benchmarks/results/phase3-baseline.json`. The Phase 8 10,000-row measurement found 4,047 uncached and 6,681 cached sample repricings per second. A mixed JSON Lines batch ran at 7,048 rows/s with one worker and 9,200 rows/s with four, with identical output hashes. These single-run host measurements exclude Docker build time and are not throughput guarantees; full methods and environment are in `benchmarks/results/phase8-batch.json`.

## 7. Trade-Off Analysis & Scalability Limits

**TODO:** Replace projected bottlenecks with measurements and explain the delivered design's 10× scaling behavior.

## 8. AI Assistance Audit Log

AI assistance was used to interpret the brief and implement the engine. The first generated discount exponent counted periods from issue instead of settlement, making the sample dirty price 768.95 for a near-par bond. A local run exposed the mistake; the exponent now subtracts the settlement position on the coupon grid and a numeric regression test checks it. Later reviews identified a midpoint-only solver mislabeled Brent and numeric overflow/rounding errors; these were corrected and tested. The Phase 3 sample clean price and risk measures were checked against QuantLib 1.44. See `docs/ai_assistance_log.md` for the audit draft. **TODO:** Candidate to confirm all AI tools and exact models used.

This is a draft, not a ready submission. Complete the candidate details, implementation evidence, benchmarks, and audit log before the deadline.

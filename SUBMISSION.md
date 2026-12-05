# Problem 1 — High-Precision Bond Pricing Engine

Candidate Name: **TODO — candidate to provide**  
Institution & Roll Identifier: **TODO — candidate to provide**  
GitHub Repository Link: **TODO — after publication**  
Target Commit Hash: **TODO — after code freeze**

## 1. Problem Definition

Build a deterministic, high-throughput bond valuation engine that handles financial conventions, cash-flow schedules, market data, and a separate demand elasticity scenario.

## 2. Solution Approach with Use Case

The current runnable foundation reads a sample fixed-rate bond and yield, validates its limited supported conventions, constructs regular coupon flows, and returns prices and accrued interest. Further instrument and convention support is planned in the separately supplied specification. Design choices and limitations will be updated to reflect delivered functionality.

## 3. User Interface Design

A command-line demo emits JSON. The planned interface adds individual valuation, yield solving, batch, demand, and benchmark commands.

## 4. System Architecture & Technical Approach

The planned modular Python engine separates validation, schedules, cash flows, pricing, solvers, risk, and serialization. The initial implementation uses Python's standard library and a pinned container base.

## 5. Invariants, Concurrency & Edge Conditions

Starter tests cover deterministic output, clean/dirty/accrued reconciliation, price decrease as yield rises, and rejection of unsupported terms. Additional invariants and concurrency tests remain to be implemented.

## 6. Empirical Benchmarks & Performance Metrics

**TODO:** Insert measured results, baseline, environment, and methodology. No benchmark has been run yet.

## 7. Trade-Off Analysis & Scalability Limits

**TODO:** Replace projected bottlenecks with measurements and explain the delivered design's 10× scaling behavior.

## 8. AI Assistance Audit Log

AI assistance was used to interpret the brief and create this starter repository. The first generated discount exponent counted periods from issue instead of settlement, making the sample dirty price 768.95 for a near-par bond. A local run exposed the mistake; the exponent now subtracts the settlement position on the coupon grid and a numeric regression test checks the result. **TODO:** Record the specific AI engine and all other tools actually used, and verify the final corrected value against a financial reference.

This is a draft, not a ready submission. Complete the candidate details, implementation evidence, benchmarks, and audit log before the deadline.

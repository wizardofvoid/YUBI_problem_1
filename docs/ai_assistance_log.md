# AI assistance audit draft

AI assistance helped interpret the assignment and implement and review the Python engine. The candidate must confirm the exact models and any additional tools before submission.

| Finding | Detection | Correction and verification |
|---|---|---|
| Discount exponent initially counted from issue, producing a near-par sample dirty price of 768.95 | Local sample run | Rebased the exponent at settlement; the golden sample regression test and QuantLib comparison now check the result. |
| Yield solver reported `BRENT` while using midpoint-only bisection | Code review | Implemented safeguarded Brent interpolation; yield round-trip and boundary tests check convergence. |
| Demand accepted Boolean and numeric-string inputs, could underflow a price ratio, and could return non-finite revenue | Review comments and edge-case reproduction | Added numeric type validation, stable logarithmic ratio, output finiteness checks, and regression tests. |
| Output rounding and flat-request default reporting differed from the specified boundary behavior | Review comments and numeric examples | Corrected float-to-Decimal monetary quantization and recorded only defaults actually applied; regression tests cover both. |

Phase 3 validation includes a standalone Decimal reference, fixed-seed property cases, QuantLib 1.44 comparison for the matching regular sample, and clean-container tests. The Decimal oracle was written under the same project interpretation, so it is partial independent evidence; QuantLib provides a separate implementation check for the measured sample.

During Phase 6, the implementation-plan zero-coupon price was found to differ from both the direct Decimal formula and QuantLib 1.44. The plan value was corrected, and a regression test records the verified result.

The Phase 5 PR review identified five calendar and test concerns. The calendar range, file-loading boundary, direct-pricing calendar identity, and past-payment coverage behavior were checked against the local code and corrected with regression tests. The yield round-trip test tolerance was tightened to the specification.

The Phase 10 PR review found that the focused benchmark wrote its summary before checking correctness, the scale result lacked provenance, and separate summary and audit writes could leave a mismatched pair. Correctness checks now run before publication; each focused and kernel result combines summary and audit in one atomically replaced file; the scale result records source, input and invocation provenance. Publication failure and combined-result tests cover the evidence writer.

Phase 7 curve pricing was implemented with help drafting the parser, interpolation, result mapping, demo, and regression cases. The interpolation golden was checked against the plan's 0.964077510866 value; settlement normalization, adjusted dates, factors above one, and invalid curve inputs have tests.

The Phase 6 PR review found a valid 1201-flow edge case for a 100-year monthly bond with two short stubs and two calendar test gaps. The flow cap and tests were corrected, then checked with the full clean-container suite. The README inconsistency reported on the PR's reviewed commit was already corrected on the local Phase 7 branch.

Phase 8 began with `cProfile` measurements of the Phase 3 baseline and the current engine before optimisation. AI assistance helped separate reusable contract calculations from settlement-specific work, add a bounded cache and ordered streaming batch executor, and draft cache/concurrency regressions. The first cache timing exposed a falsey-empty-cache bug, which was fixed before the reported measurements. Saved 10,000-row results show identical one-worker and four-worker output hashes.

In Phase 9, AI assistance mapped SPEC invariants to existing and new tests, drafted a randomized CLI fuzz harness and five isolated source mutations, and extended the benchmark suite. The first new invariant run exposed two mistakes in the drafted test inputs; both were corrected. The initial mutation harness counted test setup errors as detection; its checks were tightened to require assertion failures, and all five mutations were rerun successfully. The measured 10-year warm repricing target was missed and is reported as such in `docs/phase9_evidence.md`.

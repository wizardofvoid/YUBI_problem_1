# AI assistance audit draft

AI assistance helped interpret the assignment and implement and review the Python engine. The candidate must confirm the exact models and any additional tools before submission.

| Finding | Detection | Correction and verification |
|---|---|---|
| Discount exponent initially counted from issue, producing a near-par sample dirty price of 768.95 | Local sample run | Rebased the exponent at settlement; the golden sample regression test and QuantLib comparison now check the result. |
| Yield solver reported `BRENT` while using midpoint-only bisection | Code review | Implemented safeguarded Brent interpolation; yield round-trip and boundary tests check convergence. |
| Demand accepted Boolean and numeric-string inputs, could underflow a price ratio, and could return non-finite revenue | Review comments and edge-case reproduction | Added numeric type validation, stable logarithmic ratio, output finiteness checks, and regression tests. |
| Output rounding and flat-request default reporting differed from the specified boundary behavior | Review comments and numeric examples | Corrected float-to-Decimal monetary quantization and recorded only defaults actually applied; regression tests cover both. |

Phase 3 validation includes a standalone Decimal reference, fixed-seed property cases, QuantLib 1.44 comparison for the matching regular sample, and clean-container tests. The Decimal oracle was written under the same project interpretation, so it is partial independent evidence; QuantLib provides a separate implementation check for the measured sample.

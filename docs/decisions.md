# Engineering decisions

## Phase 3: independent oracle and baseline

The Phase 3 reference pricer in `tests/reference/decimal_pricer.py` is intentionally independent of production pricing modules. It implements only the Phase 1 regular ACT/365F, period-basis bond formulas with high-precision `Decimal` arithmetic. It is a verification oracle, not a second production engine.

The baseline benchmark measures the in-process valuation kernel, one parsed request, and a 100-request loop separately from Docker build time and JSON file I/O. The measured host results and environment are in `benchmarks/results/phase3-baseline.json`. They are a baseline, not a throughput guarantee.

QuantLib 1.44 verifies the regular sample with a semiannual unadjusted schedule and `ActualActual(ISMA, schedule)`, which matches the engine's period-basis discounting. QuantLib returned clean price per 100 **101.63048182127216**, accrued per 100 **1.193370165745855**, Macaulay duration **3.3567779047516777**, modified duration **3.235448582893183**, and convexity **12.972942068874508**. The engine's unrounded clean price and risk measures agree within `1e-6`; accrued is compared after the engine's two-decimal money rounding.

Before documenting the February 30/360 case, QuantLib's `Thirty360(USA).yearFraction(28 February 2026, 31 August 2026)` returned **0.5**. The Phase 4 table in `SPEC.md` gives **0.508333333333** for its explicitly non-EOM variant. This is a convention difference to resolve when implementing 30/360; the Phase 3 engine does not support 30/360. The test records QuantLib's actual result and makes no claim that the two rules are equivalent.

The Decimal pricer is independent of the engine's implementation but follows formulas chosen by the same author. Agreement with it is partial evidence; QuantLib adds an external check for the matched sample conventions.

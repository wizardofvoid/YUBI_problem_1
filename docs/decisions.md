# Engineering decisions

## Phase 3: independent oracle and baseline

The Phase 3 reference pricer in `tests/reference/decimal_pricer.py` is intentionally independent of production pricing modules. It implements only the Phase 1 regular ACT/365F, period-basis bond formulas with high-precision `Decimal` arithmetic. It is a verification oracle, not a second production engine.

The baseline benchmark measures the in-process valuation kernel separately from Docker build time and JSON file I/O. Results are environment-dependent and are not performance claims until recorded with the repository's benchmark command.

QuantLib comparison tests are deferred until the reference dependency is installed in the dedicated test image. No QuantLib result is claimed by this phase.

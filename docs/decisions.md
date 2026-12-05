# Engineering decisions

## Phase 3: independent oracle and baseline

The Phase 3 reference pricer in `tests/reference/decimal_pricer.py` is intentionally independent of production pricing modules. It implements only the Phase 1 regular ACT/365F, period-basis bond formulas with high-precision `Decimal` arithmetic. It is a verification oracle, not a second production engine.

The baseline benchmark measures the in-process valuation kernel, one parsed request, and a 100-request loop separately from Docker build time and JSON file I/O. The measured host results and environment are in `benchmarks/results/phase3-baseline.json`. They are a baseline, not a throughput guarantee.

QuantLib 1.44 verifies the regular sample with a semiannual unadjusted schedule and `ActualActual(ISMA, schedule)`, which matches the engine's period-basis discounting. QuantLib returned clean price per 100 **101.63048182127216**, accrued per 100 **1.193370165745855**, Macaulay duration **3.3567779047516777**, modified duration **3.235448582893183**, and convexity **12.972942068874508**. The engine's unrounded clean price and risk measures agree within `1e-6`; accrued is compared after the engine's two-decimal money rounding.

Before documenting the February 30/360 case, QuantLib's `Thirty360(USA).yearFraction(28 February 2026, 31 August 2026)` returned **0.5**. The Phase 4 table in `SPEC.md` gives **0.508333333333** for its explicitly non-EOM variant. This is a convention difference to resolve when implementing 30/360; the Phase 3 engine does not support 30/360. The test records QuantLib's actual result and makes no claim that the two rules are equivalent.

The Decimal pricer is independent of the engine's implementation but follows formulas chosen by the same author. Agreement with it is partial evidence; QuantLib adds an external check for the matched sample conventions.

## Phase 4: day-count conventions

The engine follows the explicit US 30/360 rules in `SPEC.md`, including its `end_of_month` switch. For 28 February to 31 August 2026, this produces 0.508333333333 without EOM and 0.5 with EOM; QuantLib's `Thirty360(USA)` returns 0.5. We retain the specified rule and limit direct QuantLib price comparisons to the regular sample dates, where the conventions agree.

For each supported day count, a QuantLib 1.44 bond with an unadjusted semiannual schedule verifies the sample's `ACCRUAL` coupons and `DAY_COUNT` yield-basis clean price and accrued interest. `ActualActual(ISMA, schedule)` supplies the ICMA reference schedule. The independent checks are limited to regular periods; stub and calendar behavior comes in later phases.

## Phase 5: settlement and calendars

Settlement on a weekend or listed holiday is allowed if it is otherwise in the instrument's date interval. Settlement itself is not adjusted. Entitlement follows the contractual coupon date; a buyer-owned coupon whose adjusted payment date is on or before settlement is rejected as `INVALID_SETTLEMENT`. This keeps the rule deterministic without assuming a market-specific settlement calendar.

The Phase 5 boundary dates were checked: 2026-05-30 and 2026-08-01 are Saturdays; 2028-01-15 is Saturday, 2028-01-14 is Friday, and 2028-01-16 is Sunday. Thus the following-adjustment case with settlement on 2028-01-16 is intentionally a non-business-day settlement, and the 2028-01-15 coupon belongs to the seller.

## Phase 6: stubs and zero-coupon bonds

Contractual coupon boundaries and reference-grid dates are separate. The grid remains anchored to maturity or the explicit penultimate coupon date. Periodic stub coupons sum the covered fractions of each reference period, which matters for a long stub spanning more than one quasi-coupon interval. Yield discount times use positions on that same grid; payment-date adjustment does not change them. A zero-coupon bond uses the compounding frequency to form its reference grid but has only one redemption flow and zero accrued interest.

The implementation plan's zero-coupon value was corrected from 70.8918813771 to **70.8918813710** per 100. Direct 50-digit Decimal arithmetic gives 70.8918813709771586, and QuantLib 1.44 gives 70.89188137097722 for 100 / (1 + 0.07/2)^10. The plan's earlier digits were inconsistent with both references. QuantLib also matches the short and long final-stub clean prices and an end-of-month schedule within 1e-6 using `ActualActual(ISMA, schedule)`.

## PR 9 calendar follow-up

`WEEKENDS_ONLY` now covers Python's complete representable date interval and uses version 1.0.1 because its data and digest changed. Calendar files are read only in `service`; the calendar module validates in-memory data and adjusts dates. Direct pricing requires the supplied calendar ID to match the request, and only buyer-owned payments require calendar coverage. The yield round-trip regression uses the specification's 1e-10 tolerance.

## Phase 7: curve pricing

Curve nodes accept `{date, discount_factor}` objects; two-element `[date, discount_factor]` arrays are also accepted. Dates must increase from the curve date, and factors must be finite and positive. The curve is anchored at factor 1 on its curve date. Linear interpolation in log factors produces positive interpolated factors and corresponds to a constant forward rate between nodes. Pricing uses each adjusted payment date and divides its curve factor by the settlement factor. Dates beyond the last node are rejected. Curve output has null yield and risk fields; the trace reports the settlement-relative discount factor.

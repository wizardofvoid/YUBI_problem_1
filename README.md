# Yubi Campus Challenge — Problem 1

This repository implements fixed-rate and zero-coupon bond pricing from yields or discount curves, price-to-yield solving, risk measures for yield pricing, streaming batch valuation, and a separate demand elasticity scenario. Later-phase verification work in `SPEC.md` remains planned.

## One-command sample

With Docker and GNU Make installed:

```sh
make run
```

This builds the pinned Python image and runs a deterministic JSON sample. `make test` builds a separate test image with QuantLib 1.44 and Hypothesis, then runs the tests. The clean-container CI job checks the build and sample under a 180-second limit. `make benchmark` runs current kernel, cache, and mixed batch measurements with your host Python. Results go under `benchmarks/results/`; the saved Phase 3 baseline is retained.

Without Make, use `docker build -t yubi-bondengine .` followed by `docker run --rm yubi-bondengine`. For local Python 3.13 development, set `PYTHONPATH=src` and run `python -m bondengine demo`.

## Current execution flow

The demo values `data/samples/bond.json` from a yield and `data/samples/curve.json` from a discount curve, then shows a rejected request. Both pricing paths build contractual cash flows and emit clean price, dirty price, and accrued interest as JSON.

The engine supports regular fixed-rate bonds with annual, semiannual, quarterly, or monthly coupons; `PERIODIC` coupon accrual using `ACT_365_FIXED` as its day-count input; unadjusted dates; period-basis yields; price-to-yield solving; duration, convexity, DV01; and independent demand scenarios. Unsupported inputs fail explicitly. Stubs, other conventions, zero-coupon bonds, curve pricing, and batch processing remain unimplemented. The current solver uses Brent's method.

For `PERIODIC` coupons, accrued interest is the periodic coupon multiplied by the elapsed fraction of the coupon period. With the sample's `ACT_365_FIXED` convention, that fraction is elapsed days divided by days in the period, giving accrued interest of 11.93.

Valuation requests use the nested `instrument` and `market` objects shown in `data/samples/bond.json`. The original starter accepted a flat sample; callers using that shape must migrate to the nested format before using this engine. Flat valuation requests are rejected.

## Repository layout

- `src/bondengine/`: implementation and CLI entry point
- `tests/`: numerical, validation, fixed-seed property, independent Decimal, and QuantLib reference tests
- `benchmarks/`: repeatable host baseline harness and measured result
- `data/samples/`: deterministic sample input
- `data/calendars/`: versioned calendar data with explicit coverage
- `SUBMISSION.md`: submission draft to complete after implementation and measurement

The runtime has no third-party packages. `requirements.lock` records that empty dependency set; the Docker base image is pinned by digest. The test image uses `requirements-test.lock`, with exact versions of its third-party dependencies. The runtime build does not need a package download.

The Phase 3 regular sample price, accrued interest, duration, and convexity match QuantLib under the explicitly matched coupon convention. Phase 4 compares accrual coupons and day-count yield pricing against QuantLib for each supported day count. Baseline timings depend on the host; see `docs/decisions.md` for the comparisons and their limits.

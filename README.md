# Yubi Campus Challenge — Problem 1

This repository implements fixed-rate and zero-coupon bond pricing from yields or discount curves, price-to-yield solving, risk measures for yield pricing, streaming batch valuation, and a separate demand elasticity scenario.

## One-command sample

With Docker and GNU Make installed:

```sh
make run
```

This builds the pinned Python image and runs deterministic yield and curve samples. `make test` builds a separate test image with QuantLib 1.44 and Hypothesis, then runs the tests. The clean-container CI job checks the build and sample under a 180-second limit. `make benchmark` runs the kernel, cache, solver, and mixed batch workloads with host Python 3.13 and writes results under `benchmarks/results/`. `make wordcount` checks the submission report.

Without Make, use `docker build -t yubi-bondengine .` followed by `docker run --rm yubi-bondengine`. For local Python 3.13 development, set `PYTHONPATH=src` and run `python -m bondengine demo`.

## Current execution flow

The demo values `data/samples/bond.json` from a yield and `data/samples/curve.json` from a discount curve, then shows a rejected request. Both pricing paths build contractual cash flows and emit clean price, dirty price, and accrued interest as JSON.

The engine supports fixed-rate bonds with regular and stub coupon periods, zero-coupon bonds, end-of-month schedules, six day-count conventions, periodic or accrual coupons, period or day-count yield basis, five business-day rules with versioned `WEEKENDS_ONLY` and illustrative `SAMPLE_IN` calendars, yield and curve pricing, price-to-yield solving, duration, convexity, DV01, streaming JSON Lines batches, and independent demand scenarios. Unsupported inputs fail explicitly. The yield solver uses Brent's method.

Run `python -m bondengine batch --input data/samples/portfolio.jsonl --workers 4` for an ordered batch. Each output line contains its input line number and either a result or an error. A bad row does not stop later rows; an unexpected worker failure exits with code 1. Workers use spawned processes and a bounded queue of at most twice the worker count in chunks. The default is one in-process worker. Repeated contracts use a bounded per-process cache keyed by all instrument terms, reference frequency, and calendar digest.

Batch files use LF-delimited JSON Lines. CRLF is normalized to LF before the 1,000,000-byte per-row limit; bare CR is not a row delimiter.

Phase 9 evidence is in `docs/phase9_evidence.md`. Run `python tests/phase9_fuzz.py` for replayable black-box JSON checks and `python tests/phase9_mutations.py` to verify that five deliberate bugs fail existing tests. `make benchmark` includes the final focused benchmark; the saved run reports missed targets as well as met ones.

A curve quote uses `market.discount_curve` with `curve_date` and increasing `nodes`, each containing `date` and positive `discount_factor`. For example, `data/samples/curve.json` supplies a 0.93 factor one year after the curve date. The engine interpolates log factors by ACT/365F time and discounts adjusted payment dates relative to settlement. It does not extrapolate. Curve results return `null` for yield and risk fields; fixed-rate curve requests omit yield basis and compounding frequency, while zero-coupon curve requests still require compounding frequency to form the reference grid.

For fixed-rate stubs, coupon amounts and accrued interest use reference periods anchored to the maturity or explicit penultimate coupon date. A zero-coupon bond has one redemption flow, no coupon or accrued interest, and requires an explicit compounding frequency.

Calendar adjustment changes payment dates only. Accrual, coupon entitlement, and yield discounting use contractual dates. Weekend or holiday settlement is allowed; a buyer-owned coupon with adjusted payment on or before settlement is rejected. Adjusting a date outside a calendar's covered range returns `CALENDAR_ERROR`. `SAMPLE_IN` is illustrative and is not an official Indian holiday calendar.

For `PERIODIC` coupons, accrued interest is the periodic coupon multiplied by the elapsed fraction of the coupon period. With the sample's `ACT_365_FIXED` convention, that fraction is elapsed days divided by days in the period, giving accrued interest of 11.93. With `ACCRUAL` coupons, interest uses face value × annual rate × the selected day-count year fraction.

Valuation requests use the nested `instrument` and `market` objects shown in `data/samples/bond.json`. The original starter accepted a flat sample; callers using that shape must migrate to the nested format before using this engine. Flat valuation requests are rejected.

## Limits

Supported instruments are fixed-rate and zero-coupon bonds. Floating-rate, callable, amortising, inflation-linked, and credit-sensitive instruments are outside the implemented scope. Curve pricing has no curve-based risk measures or extrapolation. `SAMPLE_IN` is an illustrative calendar, not an official holiday source. The batch format uses LF or CRLF records; a bare CR is not a delimiter. The saved 10-year warm repricing run missed its 10,000/s target, and the benchmarks are host-specific measurements rather than service-level guarantees.

## Repository layout

- `src/bondengine/`: implementation and CLI entry point
- `tests/`: numerical, validation, fixed-seed property, independent Decimal, and QuantLib reference tests
- `benchmarks/`: repeatable host baseline harness and measured result
- `data/samples/`: deterministic sample input
- `data/calendars/`: versioned calendar data with explicit coverage
- `SUBMISSION.md`: technical report and submission header

The runtime has no third-party packages. `requirements.lock` records that empty dependency set; the Docker base image is pinned by digest. The test image uses `requirements-test.lock`, with exact versions of its third-party dependencies. The runtime build does not need a package download.

The Phase 3 regular sample price, accrued interest, duration, and convexity match QuantLib under the explicitly matched coupon convention. Phase 4 compares accrual coupons and day-count yield pricing against QuantLib for each supported day count. Baseline timings depend on the host; see `docs/decisions.md` for the comparisons and their limits.

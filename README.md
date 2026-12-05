# Yubi Campus Challenge — Problem 1

This repository implements regular fixed-rate bond pricing, price-to-yield solving, risk measures, and a separate demand elasticity scenario. The broader convention and instrument coverage in `SPEC.md` remains planned work.

## One-command sample

With Docker and GNU Make installed:

```sh
make run
```

This builds the pinned Python image and runs a deterministic JSON sample. `make test` runs the tests in the same image. The clean-container CI job checks the build and sample under a 180-second limit. `make benchmark` runs the local in-process baseline benchmark with your host Python.

Without Make, use `docker build -t yubi-bondengine .` followed by `docker run --rm yubi-bondengine`. For local Python 3.13 development, set `PYTHONPATH=src` and run `python -m bondengine demo`.

## Current execution flow

`data/samples/bond.json` → validate fields → generate regular unadjusted coupon dates → discount future cash flows at the supplied yield → emit clean price, dirty price, and accrued interest as JSON.

The engine supports regular fixed-rate bonds with annual, semiannual, quarterly, or monthly coupons; ACT/365 Fixed accrual; unadjusted dates; period-basis yields; price-to-yield solving; duration, convexity, DV01; and independent demand scenarios. Unsupported inputs fail explicitly. Stubs, other conventions, zero-coupon bonds, curve pricing, and batch processing remain unimplemented. The current solver uses bisection and reports that method in its result.

## Repository layout

- `src/bondengine/`: implementation and CLI entry point
- `tests/`: numerical, validation, and independent Decimal reference tests
- `data/samples/`: deterministic sample input
- `SUBMISSION.md`: submission draft to complete after implementation and measurement

The runtime has no third-party packages. `requirements.lock` records that empty dependency set; the Docker base image is pinned by digest. These choices avoid a network package install during the build.

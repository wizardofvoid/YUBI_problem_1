# Yubi Campus Challenge — Problem 1

This repository is the runnable foundation for a high-precision bond pricing engine. The current milestone implements a small, explicitly scoped fixed-rate bond example; the complete convention and instrument coverage in the separately supplied specification is planned work.

## One-command sample

With Docker and GNU Make installed:

```sh
make run
```

This builds the pinned Python image and runs a deterministic JSON sample. `make test` runs the starter tests in the same image. The clean-container CI job checks the build and sample under a 180-second limit.

Without Make, use `docker build -t yubi-bondengine .` followed by `docker run --rm yubi-bondengine`. For local Python 3.13 development, set `PYTHONPATH=src` and run `python -m bondengine demo`.

## Current execution flow

`data/samples/bond.json` → validate fields → generate regular unadjusted coupon dates → discount future cash flows at the supplied yield → emit clean price, dirty price, and accrued interest as JSON.

The starter supports only regular fixed-rate bonds with annual or semiannual coupons, ACT/365 Fixed accrual, unadjusted dates, positive face value, and a settlement strictly between issue and maturity. Unsupported inputs fail explicitly. It does not yet implement stubs, other conventions, zero-coupon bonds, curve pricing, yield solving, risk, batch processing, or demand elasticity. No performance claim is made yet.

## Repository layout

- `src/bondengine/`: implementation and CLI entry point
- `tests/`: starter numerical and validation tests
- `data/samples/`: deterministic sample input
- `SUBMISSION.md`: submission draft to complete after implementation and measurement

The runtime has no third-party packages. `requirements.lock` records that empty dependency set; the Docker base image is pinned by digest. These choices avoid a network package install during the build.

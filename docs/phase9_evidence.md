# Phase 9 evidence

The invariant IDs in SPEC §14 map to these named checks. Tests in earlier phase files remain the primary checks where they already cover the behavior.

| Invariant | Named check |
|---|---|
| INV-01 | `Phase1Tests.test_deterministic_and_reconciled` |
| INV-02 | `Phase1Tests.test_deterministic_and_reconciled` |
| INV-03 | `Phase3Properties.test_hypothesis_price_decreases_with_yield` |
| INV-04 | `Phase3Properties.test_regular_bond_invariants_against_decimal` |
| INV-05 | `Phase6Tests.test_zero_coupon_price_and_validation` |
| INV-06 | `Phase6Tests.test_periods_are_contiguous_for_all_shapes` |
| INV-07 | `Phase5Tests.test_adjusted_payment_dates_obey_business_day_rule` |
| INV-08 | `Phase2Tests.test_price_to_yield_round_trip` |
| INV-09 | `Phase9InvariantTests.test_inv_09_successful_result_contains_no_nonfinite_number`; `tests/phase9_fuzz.py` |
| INV-10 | `Phase8BatchTests.test_error_is_one_row_and_output_order_matches_workers` |
| INV-11 | `Phase9InvariantTests.test_inv_11_analytical_risk_matches_finite_differences` |
| INV-12 | `Phase9InvariantTests.test_inv_12_demand_scenario_does_not_change_bond_price` |
| INV-13 | `Phase1Tests.test_rejects_unknown_and_unsupported`; `tests/phase9_fuzz.py` |
| INV-14 | `Phase9InvariantTests.test_inv_14_request_uses_its_own_market_snapshot` |
| INV-15 | `Phase9InvariantTests.test_inv_15_face_and_redemption_scale_unrounded_price` |
| INV-16 | `Phase4Tests.test_icma_bases_agree_and_discount_times_are_ordered` |

Run the black-box harness with `python tests/phase9_fuzz.py`. It uses a printed, replayable seed; `BONDENGINE_FUZZ_SEED` sets one explicitly. It includes random mutations, missing fields, extremes, a large object and more than 10,000 curve nodes. Each request is a new CLI process with a three-second cap. Known-invalid cases must exit 2; a valid snapshot mutation must exit 0. The harness rejects `INTERNAL_ERROR`, tracebacks and non-finite successful output. These cases do not prove complete input coverage.

Run `python tests/phase9_mutations.py` for five isolated source mutations. Each selected test must pass against the unmodified isolated source before the mutation is applied; the mutated test must then fail by assertion. The source is restored by discarding a temporary copy. The mutations are: one extra ACT/360 day; FOLLOWING seeking backward; missing accrued interest; missing redemption; missing periodic coupons. All five were detected.

`make benchmark` writes the current kernel, cache/batch, focused Phase 9 and scale results to `benchmarks/results/`. The Phase 3 and Phase 8 baseline files are preserved. The saved Phase 9 run measures one 10-year semiannual bond with 10,000 cold valuations and 10,000 warm valuations, plus 1,000 price-to-yield solves. Its warm repricing throughput missed the SPEC 10,000/s target: 6,307/s. The single-request p95 target of 1 ms was met at 0.347 ms in the saved kernel run. `phase9-final.json` and `phase9-kernel.json` each contain the summary and an `audit` object with raw latency samples, source, command, input, hardware/RAM and correctness evidence. Each complete file is published by atomic replacement after verification, so an interrupted run keeps the prior complete result.

The measured bottleneck remains per-request parsing, rounding and settlement work after contract caching. At 10× load, profile a representative portfolio before changing chunk size or serialisation; measure cache memory with many distinct contracts and consider array-based cash flows or a compiled discount loop only if those costs dominate.

The paired scale run in `phase9-scale-paired.json` alternates worker order and saves both raw timings, source revision and digest, input digest, invocation, hardware and ordered output hashes. At 1k rows, median time was 0.203 s with one worker and 0.882 s with four. At 10k rows, median time was 1.251 s with one worker and 0.894 s with four. At 100k rows, median time was 12.332 s with one worker and 4.269 s with four, with identical ordered output. This workload repeats three sample rows: 66,667 successful valuations and 33,333 rejected `ACT/ACT` rows at 100k, not 100,000 successful valuations or unique instruments. These are two-run observations, not general capacity estimates. The four target commands were run individually on this host.

The PR #12 follow-up run in `benchmarks/results/phase9-batch-20261205T184041552259Z.json` alternates four paired cache and worker comparisons and records each elapsed time, source revision and dirty paths, source and input hashes, invocation, and matching output hash. Median cached and uncached repricing were 6,506/s and 4,443/s; one and four worker batches were 7,427 and 8,453 rows/s. These replace the earlier single fixed-order speed-up comparison for this 10k-row workload.

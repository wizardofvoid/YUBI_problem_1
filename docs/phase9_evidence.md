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

Run the black-box harness with `python tests/phase9_fuzz.py`. It uses a printed, replayable seed; `BONDENGINE_FUZZ_SEED` sets one explicitly. It includes random mutations, missing fields, extremes, a large object and more than 10,000 curve nodes. Each request is a new CLI process with a three-second cap. The harness checks permitted exit codes and absence of traceback text. These cases do not prove complete input coverage.

Run `python tests/phase9_mutations.py` for five isolated source mutations. It checks that each selected existing test fails by assertion, and restores the source by discarding a temporary copy. The mutations are: one extra ACT/360 day; FOLLOWING seeking backward; missing accrued interest; missing redemption; missing periodic coupons. All five were detected.

`make benchmark` writes the current kernel, cache/batch, focused Phase 9 and scale results to `benchmarks/results/`. The Phase 3 and Phase 8 baseline files are preserved. The saved Phase 9 run measures one 10-year semiannual bond with 10,000 cold valuations and 10,000 warm valuations, plus 1,000 price-to-yield solves. Its warm repricing throughput missed the SPEC 10,000/s target: 5,128/s. The single-request p95 target of 1 ms was met at 0.222 ms in the saved kernel run.

The measured bottleneck remains per-request parsing, rounding and settlement work after contract caching. At 10× load, profile a representative portfolio before changing chunk size or serialisation; measure cache memory with many distinct contracts and consider array-based cash flows or a compiled discount loop only if those costs dominate.

The saved 1k-row batch scale run shows process startup dominating: one worker took 0.147 s, four took 0.884 s. At 10k rows they were nearly equal. At 100k rows, four workers processed the identical ordered output in 6.886 s versus 15.208 s for one worker. The batch inputs repeat three sample rows; these are scale tests, not 100,000 unique instruments. These are one-run observations, not general capacity estimates. A direct `make benchmark` invocation was unavailable on this host because its old GnuWin32 Make binary failed with an Illegal System DLL Relocation error; the four target commands were run individually.

The PR #12 follow-up run in `benchmarks/results/phase9-batch-20261205T184041552259Z.json` alternates four paired cache and worker comparisons and records each elapsed time, source revision and dirty paths, source and input hashes, invocation, and matching output hash. Median cached and uncached repricing were 6,506/s and 4,443/s; one and four worker batches were 7,427 and 8,453 rows/s. These replace the earlier single fixed-order speed-up comparison for this 10k-row workload.

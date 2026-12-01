<!--
Author: Janvi Chitroda
Copyright (c) 2026 Janvi Chitroda. All rights reserved.
Project: Investment Data Recon — Portfolio
Unauthorized copying or redistribution of this content is prohibited.
-->

| Scenario | Defect type (feed/model) | Tests failed | Warnings | Recon break types | First layer |
| --- | --- | --- | --- | --- | --- |
| baseline | — | — | — | — | — |
| s01_dup_rows_handled | feed | — | warn_raw_duplicate_cdc_deliveries | — | RAW (feed) |
| s02_no_dedupe | feed, model | assert_position_completeness, assert_position_roll_forward, assert_position_source_eq_core, assert_position_unique_key | warn_raw_duplicate_cdc_deliveries | ORPHAN_IN_TARGET, QTY_BREAK | INTERMEDIATE |
| s03_ignore_deletes | model | assert_position_completeness, assert_position_roll_forward, assert_position_source_eq_core | — | ORPHAN_IN_TARGET | INTERMEDIATE |
| s04_missing_price | feed | assert_price_not_missing | — | — | RAW (feed) |
| s05_stale_price | feed | assert_price_not_stale | — | STALE_PRICE | RAW (feed) |
| s06_fx_trading_ccy | model | assert_fwd_price_source_and_ccy, assert_price_currency_correct | — | FX_CURRENCY_MISMATCH | INTERMEDIATE |
| s07_ai_on_equity | feed | assert_ai_zero_for_non_bonds | — | — | RAW (feed) |
| s08_lagging_naive | feed, model | assert_parallel_run_no_diff | — | — | — |
| s09_delete_naive | model | assert_parallel_run_no_diff | — | — | — |
| s10_lagging_fixed | feed | — | — | — | RAW (feed) |

Baseline: 20 tests, 0 failures.

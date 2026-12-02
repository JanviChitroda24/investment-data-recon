<!--
Author: Janvi Chitroda
Copyright (c) 2026 Janvi Chitroda. All rights reserved.
Project: Investment Data Recon — Portfolio
Unauthorized copying or redistribution of this content is prohibited.
-->

# Investment Data Recon

## What this is

This is a data QA reconciliation harness on synthetic portfolio data. The data is positions, prices, and FX. It runs on Snowflake and dbt.

## Why (QA mindset)

QA rebuilds the expected result from the raw CDC feed, on its own. Planted defects then prove that each test catches the bug it was written for.

## Architecture

Bronze is RAW, the generated CDC feed. Silver is staging and intermediate. Gold is core.

QA and the platform are separate lineages. QA reads RAW directly. The platform goes from staging to intermediate to core. The two meet in `recon_breaks` and `recon_layer_trace`.

A second path is incremental. Silver merges on a watermark, with a lookback and tombstones for deletes. Gold drops the tombstones. A parallel run checks that path against a full refresh.

### Data flow

```mermaid
flowchart LR
    GEN["Python generator<br>seeded +<br>defects.yml"] --> RAW
    GEN --> TRUTH
    subgraph RAW[Bronze: RAW]
        R1[positions_cdc]
        R2[transactions_cdc]
        R3["vendor_prices<br>vendor_hierarchy<br>fx_rates"]
        R4["securities<br>portfolios<br>business_calendar"]
    end
    subgraph TRUTH[TRUTH answer key]
        T1[positions_eod]
    end
    subgraph STG[Silver: staging views]
        S1[stg_positions_cdc]
        S2[stg_transactions_cdc]
        S3["stg_prices<br>/ fx<br>/ reference"]
    end
    subgraph QA[QA lineage: reads RAW directly]
        Q1[qa_expected_positions]
        Q2[qa_expected_transactions]
        Q3[qa_expected_valuation]
    end
    subgraph PLAT[Platform lineage: full refresh]
        I1[int_positions_latest]
        I2[int_prices_selected]
        C1[core_positions]
        C2[core_valuation]
    end
    subgraph INCR[Incremental path]
        N1["int_positions_latest_incr<br>merge, lookback,<br>tombstones"]
        N2[core_positions_incr]
    end
    subgraph RECON[Recon]
        X1[recon_breaks]
        X2[recon_layer_trace]
        X3[recon_parallel_run_diff]
    end
    R1 --> S1
    R2 --> S2
    R3 --> S3
    R4 --> S3
    R1 --> Q1
    R2 --> Q2
    Q1 --> Q3
    R3 --> Q3
    R4 --> Q3
    S1 --> I1 --> C1 --> C2
    S3 --> I2 --> C2
    I1 --> I2
    S1 --> N1 --> N2
    Q3 --> X1
    C2 --> X1
    X1 --> X2
    C1 --> X3
    N2 --> X3
    X1 --> RES[("RESULTS schema<br>per scenario")]
    X2 --> RES
    X3 --> RES
    RES --> APP[Streamlit demo]
```

[data_flow.png](docs/diagrams/data_flow.png)

### dbt lineage

![Lineage graph](docs/screenshots/01_lineage_graph.png)

### Price selection rule

The price rule is: required currency is the security's local currency, except FX forwards, which use the portfolio's base currency; the most recent price on or before the position date wins, and among same-date prices the highest-priority vendor wins; stale if more than 1 business day old; missing if none.

### Parallel-run finding

The naive watermark missed a row stamped before the watermark but visible after it, and dropped deletes. A 24-hour lookback and tombstones fixed both. The parallel run proved incremental equals full refresh.

### Key design decisions

- A key-pair service user connects with a least-privilege role.
- Rank the CDC events first, then drop deletes, because WHERE runs before QUALIFY.
- A full outer join shows rows missing from the platform and rows that exist only on the platform.
- Aggregate the platform side to one row per key before the join.
- This harness runs the models, then the tests. Use `dbt build` in production.
- Each scenario's results are stored in a RESULTS schema.

## Planted defects

A feed issue is copied by both lineages, so the recon still matches. A validation test catches it. A model bug fails the recon, and the layer trace names the first layer that diverged. You need both.

## Break taxonomy

The checks run from the upstream cause to the downstream symptom. The first one that fails is the break type. A wrong quantity is a quantity break even when the market value is also wrong.

| Break type | Why it is this check |
| --- | --- |
| MISSING_IN_TARGET | The key is in the QA result and absent from the platform. |
| ORPHAN_IN_TARGET | The key is on the platform and absent from the QA result. |
| QTY_BREAK | Both sides have the key, and the quantities differ. |
| FX_CURRENCY_MISMATCH | The price currencies differ. |
| PRICE_BREAK | The prices differ. |
| MV_BREAK | The market values differ after quantity, currency, and price agreed. |
| AI_BREAK | Accrued interest differs after the earlier checks agreed. |
| STALE_PRICE | The platform price is more than one business day old. |
| MATCH | Every check above passed. |

## Test coverage

```mermaid
flowchart TB
    subgraph M[Models under test]
        direction LR
        TR["TRUTH<br>positions_eod"]
        STG[stg_positions_cdc]
        QAP["qa_expected<br>positions"]
        QAT["qa_expected<br>transactions"]
        CP[core_positions]
        CV[core_valuation]
        RB[recon_breaks]
        PD["recon_parallel<br>run_diff"]
    end
    subgraph T[20 tests]
        direction LR
        G1["<b>Testing the tester</b><br>qa_rebuild_matches_truth"]
        G2["<b>Raw feed (warn)</b><br>raw_duplicate_cdc_deliveries"]
        G3["<b>Positions</b><br>not_null · unique_key<br>sign_rule · completeness<br>roll_forward"]
        G4["<b>Prices</b><br>not_missing · positive<br>currency_correct<br>vendor_hierarchy · not_stale"]
        G5["<b>MV · AI · FX</b><br>mv_recalculation<br>ai_zero_for_non_bonds<br>ai_within_one_coupon<br>fwd_price_source_and_ccy"]
        G6["<b>Recon comparison</b><br>position_source_eq_core<br>price_source_eq_core<br>mv_source_eq_core"]
        G7["<b>Parallel run</b><br>parallel_run_no_diff"]
    end
    TR --> G1
    QAP --> G1
    STG --> G2
    CP --> G3
    QAP --> G3
    QAT --> G3
    CV --> G4
    CV --> G5
    RB --> G6
    PD --> G7
```

[test_coverage.png](docs/diagrams/test_coverage.png)

## How to run

From the repo root.

Python 3.11 or 3.12 is required. dbt 1.11 does not support Python 3.14 yet.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill in `.env`.

Run dbt through `python run.py dbt <args>`, not plain `dbt`. `run.py` loads `.env` and passes `--profiles-dir .`. Example: `python run.py dbt debug`.

`generate`, `build`, and `parallel` take `--scenario`.

```bash
python run.py generate --scenario baseline
python run.py build --scenario baseline
python run.py parallel --scenario baseline
python run.py matrix
```

On a fresh setup, run `parallel` once before `matrix`. The matrix copies `RECON_PARALLEL_RUN_DIFF` into the results schema.

## Demo

The app is read-only. It shows the stored results.

```bash
streamlit run app/streamlit_app.py
```

![Overview matrix](docs/screenshots/streamlit_01_overview_matrix.png)

![s08 parallel diff](docs/screenshots/streamlit_09_s08_parallel_diff.png)

## Detection matrix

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

s01 and s10 pass by design: duplicates are handled, and the fixed incremental load catches the late row.

## What's out of scope

Forward valuation, day-count conventions, and performance testing are out of scope.

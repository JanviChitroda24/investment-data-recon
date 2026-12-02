# Investment Data Recon — Test Plan

## 1. Scope

In scope: positions, prices, market value, accrued interest, FX forwards, and the incremental load path.

Out of scope: forward valuation models, day-count conventions, performance testing.

## 2. Approach

QA rebuilds the expected positions and valuations independently from the raw CDC feed and never reads the platform's staging or intermediate models. A full outer join compares the QA rebuild against the platform output, and every key gets one label: MATCH or a break type. A layer trace names the first layer where the platform diverged.

Feed issues are copied by both lineages, so the recon still says MATCH. Property tests on the data itself catch those. Model bugs fail the recon and are traced to a layer. Both kinds of check are needed.

Defects are planted on purpose through `defects.yml`, so each test is proven to catch the bug it was written for. A parallel run compares the incremental load against a full refresh.

## 3. Test cases

Twenty test cases, one per dbt test, grouped the same way as in the Streamlit matrix.

| ID | Category | Test | What it checks | Triggering scenario | Expected result |
| --- | --- | --- | --- | --- | --- |
| TC-01 | Testing the tester | assert\_qa\_rebuild\_matches\_truth | QA rebuild equals the TRUTH answer key | None (must always pass) | Pass in every scenario |
| TC-02 | Raw feed | warn\_raw\_duplicate\_cdc\_deliveries | Repeated cdc\_seq in the raw feed | s01, s02 | Warn |
| TC-03 | Positions | assert\_position\_completeness | Platform row count per date equals QA | s02, s03 | Fail |
| TC-04 | Positions | assert\_position\_not\_null | Key fields and quantity are never null | Guard, none planted | Pass |
| TC-05 | Positions | assert\_position\_roll\_forward | Yesterday + net transactions = today | s02, s03 | Fail |
| TC-06 | Positions | assert\_position\_sign\_rule | No negative quantity unless shorts are allowed (FX forwards excluded) | Guard, none planted | Pass |
| TC-07 | Positions | assert\_position\_source\_eq\_core | Platform quantities equal the QA rebuild | s02, s03 | Fail |
| TC-08 | Positions | assert\_position\_unique\_key | One row per portfolio, security, and date | s02 | Fail |
| TC-09 | Prices | assert\_price\_currency\_correct | Price currency is local, or base currency for FX forwards | s06 | Fail |
| TC-10 | Prices | assert\_price\_not\_missing | Every valued position has a selected price | s04 | Fail |
| TC-11 | Prices | assert\_price\_not\_stale | Price is at most 1 business day old | s05 | Fail |
| TC-12 | Prices | assert\_price\_positive | Prices are greater than zero | Guard, none planted | Pass |
| TC-13 | Prices | assert\_price\_source\_eq\_core | Platform price equals the QA price | Guard, none planted | Pass |
| TC-14 | Prices | assert\_price\_vendor\_hierarchy | Highest-priority vendor wins on the same date | Baseline exercises the fallback (EQ\_AAPL day-4 gap) | Pass |
| TC-15 | Accrued interest | assert\_ai\_zero\_for\_non\_bonds | Only bonds carry accrued interest | s07 | Fail |
| TC-16 | Accrued interest | assert\_ai\_within\_one\_coupon | Accrued interest is between 0 and one coupon | Guard, none planted | Pass |
| TC-17 | FX forward | assert\_fwd\_price\_source\_and\_ccy | Forwards are priced in the portfolio's base currency | s06 | Fail |
| TC-18 | Market value | assert\_mv\_recalculation | MV = quantity × price × multiplier × FX | Guard, none planted | Pass |
| TC-19 | Market value | assert\_mv\_source\_eq\_core | Platform MV equals the QA MV | Guard, none planted | Pass |
| TC-20 | Parallel run | assert\_parallel\_run\_no\_diff | Incremental output equals full refresh | s08, s09 fail; s10 passes | Fail in s08 and s09, pass in s10 |

Guard tests have no planted defect. They protect against future regressions and must pass in every scenario.

## 4. Entry criteria

- Snowflake connects with the key-pair service user.
- The scenario's data is generated.
- All dbt models build without errors.

## 5. Exit criteria

- Baseline: all 20 tests pass, 0 failures.
- Every planted defect fails at least one test.
- s10: the fixed incremental load matches the full refresh, with zero diff rows.

## 6. Cycle estimate

| Step | Time |
| --- | --- |
| One scenario (generate, build, test) | 4–5 minutes |
| Full matrix (11 scenarios) | 45–60 minutes |
| One parallel run | 8–12 minutes |
| Review and triage | About 30 minutes |
| Full regression cycle | About 1.5–2 hours, automated except for the review |

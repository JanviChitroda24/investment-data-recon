-- Platform bug checks: build with the named var on, run the matching query, then rebuild clean.
-- Bug off: every query returns 0 rows. Bug on: it shows the planted defect.
use role RECON_ROLE;
use warehouse RECON_WH;

-- 1. bug_ignore_deletes  (build with --vars '{bug_ignore_deletes: true}')
--    Expect 1 row: the cancelled P_USD2 / EQ_MSFT holding on 2026-11-06 (the ghost).
select * from RECON_DB.DEV_CORE.CORE_POSITIONS
where portfolio_id = 'P_USD2' and security_id = 'EQ_MSFT';

-- 2. bug_no_dedupe  (build with --vars '{bug_no_dedupe: true}')
--    Expect ~15 keys with 2 versions each (the corrected keys survive twice).
select portfolio_id, security_id, as_of_date, count(*) as versions
from RECON_DB.DEV_CORE.CORE_POSITIONS
group by 1, 2, 3 having count(*) > 1
order by 1, 2, 3;

-- 3. bug_fx_trading_ccy  (build with --vars '{bug_fx_trading_ccy: true}')
--    Expect 10 rows: platform priced the P_EUR1 forward in USD while QA used EUR.
select p.as_of_date, p.price_ccy as platform_ccy, q.price_ccy as qa_ccy
from RECON_DB.DEV_CORE.CORE_VALUATION p
join RECON_DB.DEV_QA.QA_EXPECTED_VALUATION q
  on  q.portfolio_id = p.portfolio_id
  and q.security_id  = p.security_id
  and q.as_of_date   = p.as_of_date
where p.security_id = 'FX_FWD_USDCAD'
  and p.price_ccy <> q.price_ccy
order by p.as_of_date;

-- 4. Row counts, platform vs QA (bug off: equal; ignore_deletes: +1; no_dedupe: +16)
select 'PLATFORM' as side, count(*) from RECON_DB.DEV_CORE.CORE_POSITIONS
union all
select 'QA', count(*) from RECON_DB.DEV_QA.QA_EXPECTED_POSITIONS;
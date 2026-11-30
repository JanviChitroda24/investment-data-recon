-- Feed defect checks: each query shows its defect under demo and nothing under baseline.
use role RECON_ROLE;
use warehouse RECON_WH;

-- 1. dup_cdc_rows: cdc_seq delivered more than once (demo: 3 rows, baseline: 0)
select cdc_seq, portfolio_id, security_id, as_of_date, count(*) as deliveries
from RECON_DB.RAW.POSITIONS_CDC
group by 1, 2, 3, 4 having count(*) > 1;

select cdc_seq, op, load_ts, portfolio_id, security_id, as_of_date, quantity
from RECON_DB.RAW.POSITIONS_CDC
where as_of_date = '2026-11-04' and portfolio_id = 'P_USD1'
and security_id in ('EQ_AAPL', 'EQ_MSFT', 'EQ_NVDA')
order by security_id, load_ts;

-- 2. lagging_row: rows visible later than their load_ts (demo: 1 NVDA row, baseline: 0)
select * from RECON_DB.RAW.POSITIONS_CDC
where visible_at <> load_ts;

-- 3. missing_vendor_price: Bund prices on day 1 (demo: 0 rows, baseline: 3)
select * from RECON_DB.RAW.VENDOR_PRICES
where security_id = 'BD_BUND31' and price_date = '2026-11-02';

-- 4. stale_price: last XOM price date (demo: 2026-11-06, baseline: 2026-11-13)
select max(price_date) as last_price_date
from RECON_DB.RAW.VENDOR_PRICES
where security_id = 'EQ_XOM';

-- 5. ai_on_equity: accrued interest on anything that isn't a bond (demo: AAPL day 9, baseline: 0)
select c.portfolio_id, c.security_id, c.as_of_date, c.accrued_interest
from RECON_DB.RAW.POSITIONS_CDC c
join RECON_DB.RAW.SECURITIES s on s.security_id = c.security_id
where s.asset_class <> 'BOND' and c.accrued_interest::number(18,2) <> 0;

-- 6. Truth follows the real source changes (demo: NVDA day 7 is +100 vs baseline, AAPL day 9 has 125.00)
select portfolio_id, security_id, as_of_date, quantity, accrued_interest
from RECON_DB.TRUTH.POSITIONS_EOD
where (portfolio_id, security_id, as_of_date) in (
('P_USD1', 'EQ_NVDA', '2026-11-10'),
('P_USD1', 'EQ_AAPL', '2026-11-12'));
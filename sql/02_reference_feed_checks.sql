-- Sanity checks on the reference feeds: vendor prices, hierarchy, FX rates.
use role RECON_ROLE;
use warehouse RECON_WH;


-- 1. Hierarchy: expect VENDOR_A 1, VENDOR_B 2, VENDOR_C 3
select * from RECON_DB.RAW.VENDOR_HIERARCHY order by priority::int;

-- 2. Coverage: rows and securities priced per day (should be steady, day 4 one row short)
select price_date, count(*) as n_rows, count(distinct security_id) as n_securities
from RECON_DB.RAW.VENDOR_PRICES
group by 1 order by 1;

-- 3. Baseline gap: AAPL on day 4 should have only VENDOR_B and VENDOR_C
select vendor_id, price, price_ccy
from RECON_DB.RAW.VENDOR_PRICES
where security_id = 'EQ_AAPL' and price_date = '2026-11-05'
order by vendor_id;

-- 4. Pass/fail: duplicate price rows (expect 0)
select vendor_id, security_id, price_date, price_ccy, count(*)
from RECON_DB.RAW.VENDOR_PRICES
group by 1, 2, 3, 4 having count(*) > 1;

-- 5. Pass/fail: non-positive prices (expect 0)
select * from RECON_DB.RAW.VENDOR_PRICES where price::number(18,8) <= 0;

-- 6. Pass/fail: vendors more than 0.2% apart for the same security, date and ccy (expect 0)
select security_id, price_date, price_ccy,
       min(price::number(18,8)) as lo, max(price::number(18,8)) as hi
from RECON_DB.RAW.VENDOR_PRICES
group by 1, 2, 3
having max(price::number(18,8)) / min(price::number(18,8)) - 1 > 0.002;

-- 7. Forward marks: each forward should have USD plus its holder's base ccy
select security_id, price_ccy, count(*) as n
from RECON_DB.RAW.VENDOR_PRICES
where security_id like 'FX_FWD%'
group by 1, 2 order by 1, 2;

-- 8. FX shape: expect 6 directed pairs per business day
select rate_date, count(*) as n_pairs
from RECON_DB.RAW.FX_RATES
group by 1 order by 1;

-- 9. Pass/fail: inverse pairs that don't multiply to 1 (expect 0)
select a.rate_date, a.from_ccy, a.to_ccy, a.rate, b.rate as inverse_rate
from RECON_DB.RAW.FX_RATES a
join RECON_DB.RAW.FX_RATES b
  on b.rate_date = a.rate_date and b.from_ccy = a.to_ccy and b.to_ccy = a.from_ccy
where abs(a.rate::number(18,8) * b.rate::number(18,8) - 1) > 0.000001;
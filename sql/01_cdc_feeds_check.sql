-- Sanity checks on the raw CDC feed: shape, sequence uniqueness, corrections and the ghost delete.

use role RECON_ROLE;
use warehouse RECON_WH;

-- 1. The full positions feed, in arrival order
select * from RECON_DB.RAW.POSITIONS_CDC order by cdc_seq;

-- 2. Only the corrected keys: you'll see an I with the wrong qty, then a U with the right one
select * from RECON_DB.RAW.POSITIONS_CDC
where (portfolio_id, security_id, as_of_date) in (
  select portfolio_id, security_id, as_of_date
  from RECON_DB.RAW.POSITIONS_CDC where op = 'U')
order by portfolio_id, security_id, as_of_date, cdc_seq;

-- 3. The ghost: an I on Nov 6, then a D on Nov 9
select * from RECON_DB.RAW.POSITIONS_CDC
where portfolio_id = 'P_USD2' and security_id = 'EQ_MSFT';

-- 4. Same key in truth vs the feed, side by side
select c.portfolio_id, c.security_id, c.as_of_date,
i.quantity as insert_qty, c.quantity as update_qty, t.quantity as truth_qty
from RECON_DB.RAW.POSITIONS_CDC c
join RECON_DB.RAW.POSITIONS_CDC i
on i.portfolio_id = c.portfolio_id and i.security_id = c.security_id
and i.as_of_date = c.as_of_date and i.op = 'I'
join RECON_DB.TRUTH.POSITIONS_EOD t
on t.portfolio_id = c.portfolio_id and t.security_id = c.security_id
and t.as_of_date = c.as_of_date
where c.op = 'U'
order by 1, 2, 3;

-- 5. Transactions feed: every trade is an I, plus one D for the error trade
select * from RECON_DB.RAW.TRANSACTIONS_CDC order by cdc_seq;

-- 6. cdc_seq is unique (both numbers should match)
select count(*) as rows_total, count(distinct cdc_seq) as distinct_seq
from RECON_DB.RAW.POSITIONS_CDC;

-- 7. Feed shape: rows by load slot and op (mostly I at 17:00, U + one D at 08:00)
select right(load_ts, 8) as load_slot, op, count(*) as n
from RECON_DB.RAW.POSITIONS_CDC
group by 1, 2 order by 1, 2;

-- 8. Pass/fail: corrections that don't match truth (expect 0 rows)
select c.portfolio_id, c.security_id, c.as_of_date, c.quantity, t.quantity
from RECON_DB.RAW.POSITIONS_CDC c
join RECON_DB.TRUTH.POSITIONS_EOD t
on t.portfolio_id = c.portfolio_id and t.security_id = c.security_id
and t.as_of_date = c.as_of_date
where c.op = 'U' and c.quantity <> t.quantity;
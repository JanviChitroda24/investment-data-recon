-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- prev_qty + net_txn_qty = today_qty for every key and business day after day 1.
-- A FULL OUTER JOIN of today vs yesterday, so a position that closed to zero still gets checked.
with cal as (
    select cal_date, bd_index from {{ ref('stg_business_calendar') }} where is_business_day
),
pos as (
    select p.portfolio_id, p.security_id, c.bd_index, p.quantity
    from {{ ref('core_positions') }} p
    join cal c on c.cal_date = p.as_of_date
),
txn as (
    select t.portfolio_id, t.security_id, c.bd_index, sum(t.quantity) as net_qty
    from {{ ref('qa_expected_transactions') }} t
    join cal c on c.cal_date = t.trade_date
    group by 1, 2, 3
),
pairs as (
    select
        coalesce(today.portfolio_id, yest.portfolio_id) as portfolio_id,
        coalesce(today.security_id,  yest.security_id)  as security_id,
        coalesce(today.bd_index,     yest.bd_index + 1) as bd_index,
        coalesce(yest.quantity, 0)  as prev_qty,
        coalesce(today.quantity, 0) as today_qty
    from pos today
    full outer join pos yest
      on  yest.portfolio_id = today.portfolio_id
      and yest.security_id  = today.security_id
      and yest.bd_index     = today.bd_index - 1
)
select p.*, coalesce(x.net_qty, 0) as net_qty
from pairs p
left join txn x
  on x.portfolio_id = p.portfolio_id and x.security_id = p.security_id and x.bd_index = p.bd_index
where p.bd_index > (select min(bd_index) from cal)
  and p.bd_index <= (select max(bd_index) from pos)
  and abs(p.prev_qty + coalesce(x.net_qty, 0) - p.today_qty) > {{ var('qty_tolerance') }}

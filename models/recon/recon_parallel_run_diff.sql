-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

{{ config(tags = ['parallel_run']) }}
-- Full refresh vs incremental. Each side is grouped by every compared column with a
-- row count, so duplicates count as differences (Snowflake has no EXCEPT ALL).
with full_refresh as (
    select portfolio_id, security_id, as_of_date, quantity, count(*) as n
    from {{ ref('core_positions') }}
    group by all
),
incremental as (
    -- Gold already removed tombstones, so this is the published book.
    select portfolio_id, security_id, as_of_date, quantity, count(*) as n
    from {{ ref('core_positions_incr') }}
    group by all
)
select
    case when i.n is null then 'ONLY_IN_FULL_REFRESH'
         when f.n is null then 'ONLY_IN_INCREMENTAL'
         else 'ROW_COUNT_DIFFERS' end              as side,
    coalesce(f.portfolio_id, i.portfolio_id)       as portfolio_id,
    coalesce(f.security_id,  i.security_id)        as security_id,
    coalesce(f.as_of_date,   i.as_of_date)         as as_of_date,
    coalesce(f.quantity,     i.quantity)           as quantity,
    coalesce(f.n, 0)                               as full_refresh_rows,
    coalesce(i.n, 0)                               as incremental_rows
from full_refresh f
full outer join incremental i
  on  f.portfolio_id = i.portfolio_id
  and f.security_id  = i.security_id
  and f.as_of_date   = i.as_of_date
  and equal_null(f.quantity, i.quantity)
where f.n is null or i.n is null or f.n <> i.n

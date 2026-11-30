-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Source (QA expected) vs target (platform core), one row per key.
with exp as (
    select * from {{ ref('qa_expected_valuation') }}
),

tgt as (
    -- Aggregate the target to the key grain, so duplicates show up as a
    -- quantity break instead of fanning out the join.
    select portfolio_id, security_id, as_of_date,
           count(*)               as tgt_row_count,
           sum(quantity)          as quantity,
           max(price)             as price,
           max(price_ccy)         as price_ccy,
           max(price_age_bd)      as price_age_bd,
           sum(market_value_base) as market_value_base,
           sum(accrued_interest)  as accrued_interest
    from {{ ref('core_valuation') }}
    group by 1, 2, 3
),

joined as (
    select
        coalesce(e.portfolio_id, t.portfolio_id) as portfolio_id,
        coalesce(e.security_id,  t.security_id)  as security_id,
        coalesce(e.as_of_date,   t.as_of_date)   as as_of_date,
        -- Orphans have no QA row, so the security master supplies the asset class.
        coalesce(e.asset_class, sec.asset_class) as asset_class,
        e.portfolio_id is not null as in_source,
        t.portfolio_id is not null as in_target,
        t.tgt_row_count,
        e.quantity          as src_qty,   t.quantity          as tgt_qty,
        e.price             as src_price, t.price             as tgt_price,
        e.price_ccy         as src_ccy,   t.price_ccy         as tgt_ccy,
        e.price_age_bd      as src_price_age_bd,
        t.price_age_bd      as tgt_price_age_bd,
        e.market_value_base as src_mv,    t.market_value_base as tgt_mv,
        e.accrued_interest  as src_ai,    t.accrued_interest  as tgt_ai
    from exp e
    full outer join tgt t
      on  e.portfolio_id = t.portfolio_id
      and e.security_id  = t.security_id
      and e.as_of_date   = t.as_of_date
    left join {{ ref('stg_securities') }} sec
      on sec.security_id = coalesce(e.security_id, t.security_id)
)

select *,
    tgt_mv - src_mv as mv_diff,
    case
        when in_source and not in_target then 'MISSING_IN_TARGET'
        when in_target and not in_source then 'ORPHAN_IN_TARGET'
        when {{ diff_exceeds('src_qty', 'tgt_qty', var('qty_tolerance')) }}       then 'QTY_BREAK'
        when src_ccy is distinct from tgt_ccy                                     then 'FX_CURRENCY_MISMATCH'
        when {{ diff_exceeds('src_price', 'tgt_price', var('price_tolerance')) }} then 'PRICE_BREAK'
        when {{ diff_exceeds('src_mv', 'tgt_mv', var('mv_tolerance')) }}           then 'MV_BREAK'
        when {{ diff_exceeds('src_ai', 'tgt_ai', var('ai_tolerance')) }}           then 'AI_BREAK'
        when tgt_price_age_bd > {{ var('stale_business_days') }}                  then 'STALE_PRICE'
        else 'MATCH'
    end as break_type
from joined

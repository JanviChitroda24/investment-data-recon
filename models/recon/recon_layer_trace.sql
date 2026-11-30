-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- First layer that disagrees with QA. A match has no first break.
with breaks as (
    select
        portfolio_id,
        security_id,
        as_of_date,
        break_type,
        in_source,
        src_qty,
        src_price,
        src_ccy,
        src_price_age_bd,
        src_mv,
        tgt_mv,
        src_ai,
        tgt_ai
    from {{ ref('recon_breaks') }}
    where break_type <> 'MATCH'
),

raw_layer as (
    -- Same arrival cutoff as staging, so a row that had not landed yet is not counted as lost.
    select
        trim(portfolio_id)           as portfolio_id,
        trim(security_id)            as security_id,
        cast(as_of_date as date)     as as_of_date,
        count(*)                     as raw_rows
    from {{ source('raw', 'positions_cdc') }}
    where cast(visible_at as timestamp_ntz) <= cast('{{ var("run_cutoff_ts") }}' as timestamp_ntz)
    group by 1, 2, 3
),

staging_layer as (
    select
        portfolio_id,
        security_id,
        as_of_date,
        count(*) as stg_rows
    from {{ ref('stg_positions_cdc') }}
    group by 1, 2, 3
),

intermediate_layer as (
    select
        coalesce(pos.portfolio_id, px.portfolio_id) as portfolio_id,
        coalesce(pos.security_id, px.security_id)   as security_id,
        coalesce(pos.as_of_date, px.as_of_date)     as as_of_date,
        pos.int_qty,
        pos.int_rows,
        px.int_price,
        px.int_price_ccy
    from (
        select
            portfolio_id,
            security_id,
            as_of_date,
            sum(quantity) as int_qty,
            count(*)      as int_rows
        from {{ ref('int_positions_latest') }}
        group by 1, 2, 3
    ) pos
    full outer join (
        select
            portfolio_id,
            security_id,
            as_of_date,
            max(price)     as int_price,
            max(price_ccy) as int_price_ccy
        from {{ ref('int_prices_selected') }}
        group by 1, 2, 3
    ) px
        on  pos.portfolio_id = px.portfolio_id
        and pos.security_id  = px.security_id
        and pos.as_of_date   = px.as_of_date
),

classified as (
    select
        b.portfolio_id,
        b.security_id,
        b.as_of_date,
        b.break_type,
        b.src_qty,
        b.src_price,
        b.src_ccy,
        b.src_price_age_bd,
        b.src_mv,
        b.tgt_mv,
        b.src_ai,
        b.tgt_ai,
        r.raw_rows,
        s.stg_rows,
        i.int_qty,
        i.int_price,
        i.int_price_ccy,
        -- Feed staleness first: QA carries the same old price, so the platform did not invent it.
        -- Then staging (rows lost before logic), then intermediate (value already wrong), else core.
        case
            when b.break_type = 'STALE_PRICE'
                 and b.src_price_age_bd > {{ var('stale_business_days') }}
                then 'RAW (feed)'
            when coalesce(r.raw_rows, 0) <> coalesce(s.stg_rows, 0)
                then 'STAGING'
            when b.break_type in ('QTY_BREAK', 'MISSING_IN_TARGET', 'ORPHAN_IN_TARGET')
                 and (
                     (coalesce(i.int_rows, 0) > 0) <> b.in_source
                     or {{ diff_exceeds('i.int_qty', 'b.src_qty', var('qty_tolerance')) }}
                 )
                then 'INTERMEDIATE'
            when b.break_type in ('FX_CURRENCY_MISMATCH', 'PRICE_BREAK', 'STALE_PRICE')
                 and (
                     i.int_price_ccy is distinct from b.src_ccy
                     or {{ diff_exceeds('i.int_price', 'b.src_price', var('price_tolerance')) }}
                 )
                then 'INTERMEDIATE'
            else 'CORE'
        end as first_break_layer
    from breaks b
    left join raw_layer r
        on  r.portfolio_id = b.portfolio_id
        and r.security_id  = b.security_id
        and r.as_of_date   = b.as_of_date
    left join staging_layer s
        on  s.portfolio_id = b.portfolio_id
        and s.security_id  = b.security_id
        and s.as_of_date   = b.as_of_date
    left join intermediate_layer i
        on  i.portfolio_id = b.portfolio_id
        and i.security_id  = b.security_id
        and i.as_of_date   = b.as_of_date
)

select
    portfolio_id,
    security_id,
    as_of_date,
    break_type,
    first_break_layer,
    case
        when first_break_layer = 'RAW (feed)' then
            concat('src_price_age_bd=', coalesce(to_varchar(src_price_age_bd), 'null'))
        when first_break_layer = 'STAGING' then
            concat(
                'raw_rows=', coalesce(to_varchar(raw_rows), 'null'),
                ' stg_rows=', coalesce(to_varchar(stg_rows), 'null')
            )
        when break_type in ('QTY_BREAK', 'MISSING_IN_TARGET', 'ORPHAN_IN_TARGET') then
            concat(
                'int_qty=', coalesce(to_varchar(int_qty), 'null'),
                ' src_qty=', coalesce(to_varchar(src_qty), 'null')
            )
        when break_type in ('FX_CURRENCY_MISMATCH', 'PRICE_BREAK', 'STALE_PRICE') then
            concat(
                'int_price_ccy=', coalesce(int_price_ccy, 'null'),
                ' src_ccy=', coalesce(src_ccy, 'null'),
                ' int_price=', coalesce(to_varchar(int_price), 'null'),
                ' src_price=', coalesce(to_varchar(src_price), 'null')
            )
        when break_type = 'AI_BREAK' then
            concat(
                'src_ai=', coalesce(to_varchar(src_ai), 'null'),
                ' tgt_ai=', coalesce(to_varchar(tgt_ai), 'null')
            )
        else
            concat(
                'src_mv=', coalesce(to_varchar(src_mv), 'null'),
                ' tgt_mv=', coalesce(to_varchar(tgt_mv), 'null')
            )
    end as evidence
from classified

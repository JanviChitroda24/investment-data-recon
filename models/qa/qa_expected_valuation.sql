-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- QA valuation from raw reference data and the QA position rebuild.
-- Required currency is the security local currency, except FX forwards, which are marked in the portfolio base currency.
-- The most recent price wins (today's if any vendor has one); among same-date prices, the highest-priority vendor wins.
with positions as (
    select portfolio_id, security_id, as_of_date, quantity, accrued_interest
    from {{ ref('qa_expected_positions') }}
),

securities as (
    select
        trim(security_id)                       as security_id,
        trim(asset_class)                       as asset_class,
        trim(local_ccy)                         as local_ccy,
        cast(price_multiplier as number(18, 8)) as price_multiplier
    from {{ source('raw', 'securities') }}
),

portfolios as (
    select
        trim(portfolio_id)                      as portfolio_id,
        trim(base_ccy)                          as base_ccy
    from {{ source('raw', 'portfolios') }}
),

prices as (
    select
        trim(vendor_id)                         as vendor_id,
        trim(security_id)                       as security_id,
        cast(price_date as date)                as price_date,
        cast(price as number(18, 8))            as price,
        trim(price_ccy)                         as price_ccy
    from {{ source('raw', 'vendor_prices') }}
),

hierarchy as (
    select
        trim(vendor_id)                         as vendor_id,
        cast(priority as number(38, 0))         as priority
    from {{ source('raw', 'vendor_hierarchy') }}
),

calendar as (
    select
        cast(cal_date as date)                  as cal_date,
        cast(bd_index as number(38, 0))         as bd_index
    from {{ source('raw', 'business_calendar') }}
    where cast(is_business_day as boolean)
),

fx as (
    select
        cast(rate_date as date)                 as rate_date,
        trim(from_ccy)                          as from_ccy,
        trim(to_ccy)                            as to_ccy,
        cast(rate as number(18, 8))             as rate
    from {{ source('raw', 'fx_rates') }}
),

keyed as (
    select
        p.portfolio_id,
        p.security_id,
        p.as_of_date,
        p.quantity,
        p.accrued_interest,
        s.asset_class,
        pf.base_ccy,
        s.price_multiplier,
        case
            when s.asset_class = 'FX_FWD' then pf.base_ccy
            else s.local_ccy
        end as required_price_ccy
    from positions p
    inner join securities s on s.security_id = p.security_id
    inner join portfolios pf on pf.portfolio_id = p.portfolio_id
),

candidates as (
    select
        k.portfolio_id,
        k.security_id,
        k.as_of_date,
        pr.price,
        pr.price_ccy,
        pr.price_date,
        pr.vendor_id
    from keyed k
    inner join prices pr
        on pr.security_id = k.security_id
        and pr.price_ccy = k.required_price_ccy
        and pr.price_date <= k.as_of_date
    inner join hierarchy h on h.vendor_id = pr.vendor_id
    qualify row_number() over (
        partition by k.portfolio_id, k.security_id, k.as_of_date
        order by
            pr.price_date desc,
            h.priority asc
    ) = 1
),

priced as (
    select
        k.portfolio_id,
        k.security_id,
        k.as_of_date,
        k.asset_class,
        k.base_ccy,
        k.required_price_ccy,
        k.quantity,
        k.price_multiplier,
        k.accrued_interest,
        c.price,
        c.price_ccy,
        c.price_date,
        c.vendor_id,
        -- Business-day index, not calendar days, so a weekend does not age a Friday price.
        as_of_cal.bd_index - price_cal.bd_index as price_age_bd,
        case
            when c.price is null then null
            when c.price_ccy = k.base_ccy then cast(1 as number(18, 8))
            else fx.rate
        end as fx_rate
    from keyed k
    left join candidates c
        on c.portfolio_id = k.portfolio_id
        and c.security_id = k.security_id
        and c.as_of_date = k.as_of_date
    left join calendar as_of_cal on as_of_cal.cal_date = k.as_of_date
    left join calendar price_cal on price_cal.cal_date = c.price_date
    left join fx
        on fx.rate_date = k.as_of_date
        and fx.from_ccy = c.price_ccy
        and fx.to_ccy = k.base_ccy
)

select
    portfolio_id,
    security_id,
    as_of_date,
    asset_class,
    base_ccy,
    required_price_ccy,
    quantity,
    price,
    price_ccy,
    price_date,
    vendor_id,
    price_age_bd,
    fx_rate,
    quantity * price * price_multiplier * fx_rate as market_value_base,
    accrued_interest
from priced

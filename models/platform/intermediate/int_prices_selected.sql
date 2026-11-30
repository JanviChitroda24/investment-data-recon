-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Platform price pick at the position-key grain.
-- The most recent price_date on or before as_of_date wins, then the best vendor on that date.
-- A missing price stays on the key so downstream can see it.
with positions as (
    select portfolio_id, security_id, as_of_date
    from {{ ref('int_positions_latest') }}
),

securities as (
    select security_id, asset_class, local_ccy
    from {{ ref('stg_securities') }}
),

portfolios as (
    select portfolio_id, base_ccy, trading_ccy
    from {{ ref('stg_portfolios') }}
),

keyed as (
    select
        pos.portfolio_id,
        pos.security_id,
        pos.as_of_date,
        {% if var('bug_fx_trading_ccy') %}
        -- PLANTED BUG (bug_fx_trading_ccy): FX forwards are priced in the portfolio trading currency, not its base currency.
        case
            when sec.asset_class = 'FX_FWD' then pf.trading_ccy
            else sec.local_ccy
        end as required_price_ccy
        {% else %}
        case
            when sec.asset_class = 'FX_FWD' then pf.base_ccy
            else sec.local_ccy
        end as required_price_ccy
        {% endif %}
    from positions pos
    inner join securities sec on sec.security_id = pos.security_id
    inner join portfolios pf on pf.portfolio_id = pos.portfolio_id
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
    inner join {{ ref('stg_vendor_prices') }} pr
        on pr.security_id = k.security_id
        and pr.price_ccy = k.required_price_ccy
        and pr.price_date <= k.as_of_date
    inner join {{ ref('stg_vendor_hierarchy') }} h
        on h.vendor_id = pr.vendor_id
    qualify row_number() over (
        partition by k.portfolio_id, k.security_id, k.as_of_date
        order by pr.price_date desc, h.priority asc
    ) = 1
),

calendar as (
    select cal_date, bd_index
    from {{ ref('stg_business_calendar') }}
    where is_business_day
)

select
    k.portfolio_id,
    k.security_id,
    k.as_of_date,
    k.required_price_ccy,
    c.price,
    c.price_ccy,
    c.price_date,
    c.vendor_id,
    -- Business-day index, so a weekend does not age a Friday price.
    as_of_cal.bd_index - price_cal.bd_index as price_age_bd
from keyed k
left join candidates c
    on c.portfolio_id = k.portfolio_id
    and c.security_id = k.security_id
    and c.as_of_date = k.as_of_date
left join calendar as_of_cal on as_of_cal.cal_date = k.as_of_date
left join calendar price_cal on price_cal.cal_date = c.price_date

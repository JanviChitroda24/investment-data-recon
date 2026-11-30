-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Platform valuation. FX forward marks are treated as already in base currency, so their fx_rate is 1.
-- Other assets convert the selected price currency into the portfolio base currency on as_of_date.
with positions as (
    select portfolio_id, security_id, as_of_date, quantity, accrued_interest
    from {{ ref('core_positions') }}
),

securities as (
    select security_id, asset_class, price_multiplier
    from {{ ref('stg_securities') }}
),

portfolios as (
    select portfolio_id, base_ccy
    from {{ ref('stg_portfolios') }}
),

priced as (
    select
        pos.portfolio_id,
        pos.security_id,
        pos.as_of_date,
        sec.asset_class,
        pf.base_ccy,
        px.required_price_ccy,
        pos.quantity,
        sec.price_multiplier,
        pos.accrued_interest,
        px.price,
        px.price_ccy,
        px.price_date,
        px.vendor_id,
        px.price_age_bd,
        case
            when px.price is null then null
            when sec.asset_class = 'FX_FWD' then cast(1 as number(18, 8))
            when px.price_ccy = pf.base_ccy then cast(1 as number(18, 8))
            else fx.rate
        end as fx_rate
    from positions pos
    inner join securities sec on sec.security_id = pos.security_id
    inner join portfolios pf on pf.portfolio_id = pos.portfolio_id
    left join {{ ref('int_prices_selected') }} px
        on px.portfolio_id = pos.portfolio_id
        and px.security_id = pos.security_id
        and px.as_of_date = pos.as_of_date
    left join {{ ref('stg_fx_rates') }} fx
        on fx.rate_date = pos.as_of_date
        and fx.from_ccy = px.price_ccy
        and fx.to_ccy = pf.base_ccy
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

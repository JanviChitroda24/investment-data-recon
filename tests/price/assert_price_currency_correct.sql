-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- A price must be in the security's local currency. FX forwards are marked in the portfolio base currency, so a trading-currency mark is a break.
with required as (
    select
        v.portfolio_id,
        v.security_id,
        v.as_of_date,
        v.asset_class,
        v.price_ccy,
        case
            when s.asset_class = 'FX_FWD' then p.base_ccy
            else s.local_ccy
        end as required_ccy
    from {{ ref('core_valuation') }} v
    join {{ ref('stg_securities') }} s on s.security_id = v.security_id
    join {{ ref('stg_portfolios') }} p on p.portfolio_id = v.portfolio_id
)
select *
from required
where price_ccy <> required_ccy

-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Checks currency and source only. No forward valuation in scope.
-- The mark has to be in the portfolio base currency, from the best vendor on that price date.
with forwards as (
    select
        portfolio_id,
        security_id,
        as_of_date,
        base_ccy,
        price_ccy,
        price_date,
        vendor_id
    from {{ ref('core_valuation') }}
    where asset_class = 'FX_FWD'
),
best_on_date as (
    select
        f.portfolio_id,
        f.security_id,
        f.as_of_date,
        min(h.priority) as best_priority
    from forwards f
    join {{ ref('stg_vendor_prices') }} p
        on p.security_id = f.security_id
        and p.price_date = f.price_date
        and p.price_ccy = f.price_ccy
    join {{ ref('stg_vendor_hierarchy') }} h on h.vendor_id = p.vendor_id
    group by 1, 2, 3
)
select
    f.*,
    b.best_priority,
    h.priority as chosen_priority
from forwards f
left join best_on_date b
    on b.portfolio_id = f.portfolio_id
    and b.security_id = f.security_id
    and b.as_of_date = f.as_of_date
left join {{ ref('stg_vendor_hierarchy') }} h on h.vendor_id = f.vendor_id
where f.price_ccy <> f.base_ccy
   or h.priority > b.best_priority

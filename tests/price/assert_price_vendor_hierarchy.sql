-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- The selected vendor must be the highest-priority vendor with a price for that exact date
-- in the required currency. Fails if a lower-priority vendor was chosen when a better one existed.
with chosen as (
    select portfolio_id, security_id, as_of_date, vendor_id, price_ccy, price_date
    from {{ ref('core_valuation') }}
    where price_date = as_of_date
),
best_available as (
    select c.portfolio_id, c.security_id, c.as_of_date, min(h.priority) as best_priority
    from chosen c
    join {{ ref('stg_vendor_prices') }} p
      on p.security_id = c.security_id and p.price_date = c.as_of_date and p.price_ccy = c.price_ccy
    join {{ ref('stg_vendor_hierarchy') }} h on h.vendor_id = p.vendor_id
    group by 1, 2, 3
)
select c.*, b.best_priority, h.priority as chosen_priority
from chosen c
join best_available b
  on b.portfolio_id = c.portfolio_id and b.security_id = c.security_id and b.as_of_date = c.as_of_date
join {{ ref('stg_vendor_hierarchy') }} h on h.vendor_id = c.vendor_id
where h.priority > b.best_priority

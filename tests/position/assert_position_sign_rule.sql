-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- A short is allowed only where the portfolio says so. An FX forward's sign is the trade direction, not a short.
select
    p.portfolio_id,
    p.security_id,
    p.as_of_date,
    p.quantity,
    pf.shorts_allowed
from {{ ref('core_positions') }} p
join {{ ref('stg_portfolios') }} pf on pf.portfolio_id = p.portfolio_id
join {{ ref('stg_securities') }} s on s.security_id = p.security_id
where p.quantity < 0
  and not pf.shorts_allowed
  and s.asset_class <> 'FX_FWD'

-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- A price of zero or less cannot be a market mark. A missing price is a different failure.
select
    portfolio_id,
    security_id,
    as_of_date,
    price,
    price_ccy,
    vendor_id
from {{ ref('core_valuation') }}
where price <= 0

-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- A price older than the allowed business days is stale. Weekends do not count, because price_age_bd is a business-day index.
select
    portfolio_id,
    security_id,
    as_of_date,
    price_date,
    price_age_bd,
    vendor_id
from {{ ref('core_valuation') }}
where price_age_bd > {{ var('stale_business_days') }}

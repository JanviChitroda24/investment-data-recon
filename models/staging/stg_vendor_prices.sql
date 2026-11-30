-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Typed view of vendor prices. A bad price or date should fail the cast rather than drop the row.
select
    trim(vendor_id)                             as vendor_id,
    trim(security_id)                           as security_id,
    cast(price_date as date)                    as price_date,
    cast(price as number(18, 8))                as price,
    trim(price_ccy)                             as price_ccy
from {{ source('raw', 'vendor_prices') }}

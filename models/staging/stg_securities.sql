-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Typed view of securities. Coupon fields stay null for names that do not accrue.
select
    trim(security_id)                           as security_id,
    trim(asset_class)                           as asset_class,
    trim(local_ccy)                             as local_ccy,
    cast(price_multiplier as number(18, 8))     as price_multiplier,
    cast(coupon_rate as number(18, 8))          as coupon_rate,
    cast(coupon_freq as number(38, 0))          as coupon_freq
from {{ source('raw', 'securities') }}

-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Accrued interest is one coupon period at most, and it cannot be negative. The tolerance absorbs half-up rounding.
select
    v.portfolio_id,
    v.security_id,
    v.as_of_date,
    v.quantity,
    v.accrued_interest,
    v.quantity * s.coupon_rate / s.coupon_freq as one_coupon
from {{ ref('core_valuation') }} v
join {{ ref('stg_securities') }} s on s.security_id = v.security_id
where v.asset_class = 'BOND'
  and (
      v.accrued_interest < 0
      or v.accrued_interest > v.quantity * s.coupon_rate / s.coupon_freq + {{ var('ai_tolerance') }}
  )

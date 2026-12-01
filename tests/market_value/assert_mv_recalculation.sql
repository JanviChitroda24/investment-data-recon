-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Market value must be quantity times price times multiplier times the FX rate. The multiplier comes from the security master, not from the valued row.
select
    v.portfolio_id,
    v.security_id,
    v.as_of_date,
    v.market_value_base,
    v.quantity * v.price * s.price_multiplier * v.fx_rate as recalculated_mv
from {{ ref('core_valuation') }} v
join {{ ref('stg_securities') }} s on s.security_id = v.security_id
where {{ diff_exceeds(
    'v.market_value_base',
    'v.quantity * v.price * s.price_multiplier * v.fx_rate',
    var('mv_tolerance')
) }}

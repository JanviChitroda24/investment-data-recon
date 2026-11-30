-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Typed view of FX rates. A bad rate should fail the cast rather than drop the row.
select
    cast(rate_date as date)                     as rate_date,
    trim(from_ccy)                              as from_ccy,
    trim(to_ccy)                                as to_ccy,
    cast(rate as number(18, 8))                 as rate
from {{ source('raw', 'fx_rates') }}

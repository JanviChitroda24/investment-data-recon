-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Typed view of portfolios. shorts_allowed has to be a real boolean so the sign rule can read it.
select
    trim(portfolio_id)                          as portfolio_id,
    trim(base_ccy)                              as base_ccy,
    trim(trading_ccy)                           as trading_ccy,
    cast(shorts_allowed as boolean)             as shorts_allowed
from {{ source('raw', 'portfolios') }}

-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Typed view of the positions CDC feed.
-- The visible_at filter simulates "what had arrived in raw when this run started".
select
    cast(cdc_seq as number(38, 0))              as cdc_seq,
    upper(trim(op))                             as op,
    cast(load_ts as timestamp_ntz)              as load_ts,
    cast(visible_at as timestamp_ntz)           as visible_at,
    trim(portfolio_id)                          as portfolio_id,
    trim(security_id)                           as security_id,
    cast(as_of_date as date)                    as as_of_date,
    cast(quantity as number(18, 4))             as quantity,
    cast(accrued_interest as number(18, 2))     as accrued_interest
from {{ source('raw', 'positions_cdc') }}
where cast(visible_at as timestamp_ntz) <= cast('{{ var("run_cutoff_ts") }}' as timestamp_ntz)

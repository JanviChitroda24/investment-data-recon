-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- QA rebuild of the source positions snapshot, from raw CDC only.
-- Rule: the latest CDC event per key wins; if that event is a delete, the key is gone.
with typed as (
    select
        cast(cdc_seq as number(38, 0))          as cdc_seq,
        upper(trim(op))                         as op,
        cast(load_ts as timestamp_ntz)          as load_ts,
        trim(portfolio_id)                      as portfolio_id,
        trim(security_id)                       as security_id,
        cast(as_of_date as date)                as as_of_date,
        cast(quantity as number(18, 4))         as quantity,
        cast(accrued_interest as number(18, 2)) as accrued_interest
    from {{ source('raw', 'positions_cdc') }}
    where cast(visible_at as timestamp_ntz) <= cast('{{ var("run_cutoff_ts") }}' as timestamp_ntz)
),

latest_event as (
    -- Rank FIRST, filter deletes AFTER. Filtering deletes in WHERE would
    -- remove them before ranking and resurrect deleted holdings.
    select *
    from typed
    qualify row_number() over (
        partition by portfolio_id, security_id, as_of_date
        order by load_ts desc, cdc_seq desc
    ) = 1
)

select portfolio_id, security_id, as_of_date, quantity, accrued_interest,
       load_ts as source_load_ts
from latest_event
where op <> 'D'

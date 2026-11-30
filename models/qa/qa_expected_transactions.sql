-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- QA rebuild of source transactions, from raw CDC only.
-- The cutoff matches positions: a trade that had not arrived yet is not in this run.
with typed as (
    select
        cast(cdc_seq as number(38, 0))          as cdc_seq,
        upper(trim(op))                         as op,
        cast(load_ts as timestamp_ntz)          as load_ts,
        trim(txn_id)                            as txn_id,
        trim(portfolio_id)                      as portfolio_id,
        trim(security_id)                       as security_id,
        cast(trade_date as date)                as trade_date,
        cast(quantity as number(18, 4))         as quantity
    from {{ source('raw', 'transactions_cdc') }}
    where cast(visible_at as timestamp_ntz) <= cast('{{ var("run_cutoff_ts") }}' as timestamp_ntz)
),

latest_event as (
    -- Rank first, then drop deletes. A cancel must beat the earlier insert.
    select *
    from typed
    qualify row_number() over (
        partition by txn_id
        order by load_ts desc, cdc_seq desc
    ) = 1
)

select txn_id, portfolio_id, security_id, trade_date, quantity,
       load_ts as source_load_ts
from latest_event
where op <> 'D'

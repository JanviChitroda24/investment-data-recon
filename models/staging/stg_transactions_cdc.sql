-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Typed view of the transactions CDC feed.
-- The visible_at filter simulates "what had arrived in raw when this run started".
select
    cast(cdc_seq as number(38, 0))              as cdc_seq,
    upper(trim(op))                             as op,
    cast(load_ts as timestamp_ntz)              as load_ts,
    cast(visible_at as timestamp_ntz)           as visible_at,
    trim(txn_id)                                as txn_id,
    trim(portfolio_id)                          as portfolio_id,
    trim(security_id)                           as security_id,
    cast(trade_date as date)                    as trade_date,
    cast(quantity as number(18, 4))             as quantity
from {{ source('raw', 'transactions_cdc') }}
where cast(visible_at as timestamp_ntz) <= cast('{{ var("run_cutoff_ts") }}' as timestamp_ntz)

-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

{{ config(
    materialized = 'incremental',
    unique_key = ['portfolio_id', 'security_id', 'as_of_date'],
    incremental_strategy = 'merge',
    tags = ['parallel_run']
) }}

with batch as (
    select *
    from {{ ref('stg_positions_cdc') }}
    {% if is_incremental() %}
      {% if var('incr_mode') == 'naive' %}
        -- NAIVE: strict high watermark, and deletes dropped instead of carried.
        where load_ts > (select max(max_load_ts) from {{ this }})
          and op <> 'D'
      {% else %}
        -- FIXED: look back past the watermark to catch rows that became visible late,
        -- and keep delete events so they can overwrite the old row as a tombstone.
        where load_ts > dateadd(
                  hour, -{{ var('incr_lookback_hours') }},
                  (select max(max_load_ts) from {{ this }}))
      {% endif %}
    {% endif %}
),

latest_event as (
    -- One row per key per batch: required for a deterministic MERGE.
    select *
    from batch
    qualify row_number() over (
        partition by portfolio_id, security_id, as_of_date
        order by load_ts desc, cdc_seq desc
    ) = 1
)

select portfolio_id, security_id, as_of_date, quantity, accrued_interest,
       op = 'D'  as is_deleted,
       load_ts   as max_load_ts
from latest_event

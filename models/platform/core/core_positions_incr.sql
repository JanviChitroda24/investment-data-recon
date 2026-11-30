-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

{{ config(
    materialized = 'table',
    tags = ['parallel_run']
) }}

-- Tombstones stay in silver so a delete can overwrite the prior row. Gold only publishes live positions.
select
    portfolio_id,
    security_id,
    as_of_date,
    quantity,
    accrued_interest
from {{ ref('int_positions_latest_incr') }}
where not is_deleted

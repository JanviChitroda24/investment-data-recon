-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Stored as a table so the recon reads one frozen position snapshot.
select
    portfolio_id,
    security_id,
    as_of_date,
    quantity,
    accrued_interest,
    load_ts
from {{ ref('int_positions_latest') }}

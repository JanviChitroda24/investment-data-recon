-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- One row per position key. A second row means a replay or a correction was counted twice.
select
    portfolio_id,
    security_id,
    as_of_date,
    count(*) as n
from {{ ref('core_positions') }}
group by 1, 2, 3
having count(*) > 1

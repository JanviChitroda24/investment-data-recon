-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Each date should hold the same number of position keys in QA and in core. A gap is a missing or an extra book.
with qa as (
    select as_of_date, count(distinct portfolio_id, security_id) as qa_keys
    from {{ ref('qa_expected_positions') }}
    group by 1
),
core as (
    select as_of_date, count(distinct portfolio_id, security_id) as core_keys
    from {{ ref('core_positions') }}
    group by 1
)
select
    coalesce(q.as_of_date, c.as_of_date) as as_of_date,
    coalesce(q.qa_keys, 0) as qa_keys,
    coalesce(c.core_keys, 0) as core_keys
from qa q
full outer join core c on c.as_of_date = q.as_of_date
where coalesce(q.qa_keys, 0) <> coalesce(c.core_keys, 0)

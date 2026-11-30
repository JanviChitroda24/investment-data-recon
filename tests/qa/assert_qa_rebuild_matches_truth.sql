-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- The QA rebuild must equal the generator's truth (at the final cutoff).
with qa as (
    select portfolio_id, security_id, as_of_date, quantity
    from {{ ref('qa_expected_positions') }}
),
tr as (
    select trim(portfolio_id) as portfolio_id, trim(security_id) as security_id,
           cast(as_of_date as date) as as_of_date, cast(quantity as number(18, 4)) as quantity
    from {{ source('truth', 'positions_eod') }}
)
select 'ONLY_IN_QA' as side, * from (select * from qa except select * from tr)
union all
select 'ONLY_IN_TRUTH' as side, * from (select * from tr except select * from qa)

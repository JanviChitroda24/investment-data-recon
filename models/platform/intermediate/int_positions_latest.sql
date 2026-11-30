-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Platform intermediate: latest CDC event per position key, deletes removed.
{% if var('bug_no_dedupe') %}
-- PLANTED BUG (bug_no_dedupe): no dedupe. Every CDC version survives, so keys
-- with replays or corrections are counted more than once downstream.
select portfolio_id, security_id, as_of_date, quantity, accrued_interest, load_ts
from {{ ref('stg_positions_cdc') }}
where op <> 'D'

{% elif var('bug_ignore_deletes') %}
-- PLANTED BUG (bug_ignore_deletes): the delete filter is in WHERE, which runs
-- BEFORE QUALIFY. Deletes are dropped first, so the last insert/update wins
-- and the deleted holding comes back as a ghost.
select portfolio_id, security_id, as_of_date, quantity, accrued_interest, load_ts
from {{ ref('stg_positions_cdc') }}
where op <> 'D'
qualify row_number() over (
    partition by portfolio_id, security_id, as_of_date
    order by load_ts desc, cdc_seq desc
) = 1

{% else %}
with latest_event as (
    select *
    from {{ ref('stg_positions_cdc') }}
    qualify row_number() over (
        partition by portfolio_id, security_id, as_of_date
        order by load_ts desc, cdc_seq desc
    ) = 1
)
select portfolio_id, security_id, as_of_date, quantity, accrued_interest, load_ts
from latest_event
where op <> 'D'
{% endif %}

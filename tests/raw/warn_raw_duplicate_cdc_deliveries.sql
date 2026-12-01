-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

{{ config(severity='warn') }}
-- A repeated cdc_seq is expected CDC noise. The dedupe absorbs it, so this reports the deliveries instead of failing the build.
select
    cdc_seq,
    count(*) as deliveries
from {{ ref('stg_positions_cdc') }}
group by 1
having count(*) > 1

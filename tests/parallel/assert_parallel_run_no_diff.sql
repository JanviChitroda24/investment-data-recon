-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

{{ config(tags = ['parallel_run']) }}
-- Any returned row means the incremental gold book does not match the full refresh.
select * from {{ ref('recon_parallel_run_diff') }}

-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Quantity, missing, and orphan breaks are already classified. This test returns that evidence.
select *
from {{ ref('recon_breaks') }}
where break_type in ('QTY_BREAK', 'MISSING_IN_TARGET', 'ORPHAN_IN_TARGET')

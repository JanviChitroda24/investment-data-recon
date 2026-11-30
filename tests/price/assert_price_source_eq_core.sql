-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- The platform price must match the QA price. PRICE_BREAK is already classified upstream, so this test only returns that evidence.
select *
from {{ ref('recon_breaks') }}
where break_type = 'PRICE_BREAK'

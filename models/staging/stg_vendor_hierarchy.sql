-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Typed view of vendor priority. Rank is a whole number, not a price.
select
    trim(vendor_id)                             as vendor_id,
    cast(priority as number(38, 0))             as priority
from {{ source('raw', 'vendor_hierarchy') }}

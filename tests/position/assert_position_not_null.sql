-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- A position row with a null key or a null quantity cannot be reconciled.
select
    portfolio_id,
    security_id,
    as_of_date,
    quantity
from {{ ref('core_positions') }}
where portfolio_id is null
   or security_id is null
   or as_of_date is null
   or quantity is null

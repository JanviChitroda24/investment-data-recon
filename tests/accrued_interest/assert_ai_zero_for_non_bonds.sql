-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Only a bond accrues. Interest on an equity or a forward means the source sent a value the security cannot earn.
select
    portfolio_id,
    security_id,
    as_of_date,
    asset_class,
    accrued_interest
from {{ ref('core_valuation') }}
where asset_class <> 'BOND'
  and accrued_interest <> 0

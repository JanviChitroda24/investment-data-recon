-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Every valued position needs a price. A null price means the mark, and the market value, cannot be trusted.
select
    portfolio_id,
    security_id,
    as_of_date,
    asset_class,
    quantity,
    price
from {{ ref('core_valuation') }}
where price is null

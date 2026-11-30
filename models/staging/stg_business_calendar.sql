-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

-- Typed view of the calendar. Weekend rows keep a null business-day index.
select
    cast(cal_date as date)                      as cal_date,
    cast(is_business_day as boolean)            as is_business_day,
    cast(bd_index as number(38, 0))             as bd_index
from {{ source('raw', 'business_calendar') }}

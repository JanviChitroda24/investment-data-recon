# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

from datetime import date, timedelta

from config import BLOCKED, BUSINESS_DATES, ONLY_HOLDER, SECURITIES

BY_ID = {row["security_id"]: row for row in SECURITIES}

# gatekeeper: it says no to the blocked pair, Every random trade asks tradable first.
def tradable(portfolio_id, security_id):
    holder = ONLY_HOLDER.get(security_id)
    return (portfolio_id, security_id) not in BLOCKED and (holder is None or holder == portfolio_id)

# next_business_day finds the next weekday. 
    # The 08:00 correction for Friday lands on Monday, not Saturday.
def _next_business_day(day):
    # Friday's correction has to land on Monday. A Saturday stamp would not be a business-day load.
    nxt = date.fromisoformat(day) + timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return nxt.isoformat()

# _bd turns a date into its business-day number, 1 to 10, so keys like "Nvidia day 7" can be matched.
def _bd(day):
    return BUSINESS_DATES.index(day) + 1

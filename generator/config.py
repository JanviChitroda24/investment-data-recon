# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

"""Fixed keys so a planted defect hits the same portfolio and security on every run."""
from datetime import date, timedelta

SEED = 42

PORTFOLIOS = [
    {"portfolio_id": "P_USD1", "base_ccy": "USD", "trading_ccy": "USD", "shorts_allowed": True},
    {"portfolio_id": "P_USD2", "base_ccy": "USD", "trading_ccy": "USD", "shorts_allowed": False},
    {"portfolio_id": "P_CAD1", "base_ccy": "CAD", "trading_ccy": "USD", "shorts_allowed": False},
    {"portfolio_id": "P_EUR1", "base_ccy": "EUR", "trading_ccy": "USD", "shorts_allowed": False},
]


def _equity(security_id, local_ccy):
    return {
        "security_id": security_id,
        "asset_class": "EQUITY",
        "local_ccy": local_ccy,
        "price_multiplier": "1",
        "coupon_rate": None,
        "coupon_freq": None,
    }


def _bond(security_id, local_ccy, coupon_rate, coupon_freq):
    return {
        "security_id": security_id,
        "asset_class": "BOND",
        "local_ccy": local_ccy,
        "price_multiplier": "0.01",
        "coupon_rate": coupon_rate,
        "coupon_freq": coupon_freq,
    }


def _forward(security_id, local_ccy):
    return {
        "security_id": security_id,
        "asset_class": "FX_FWD",
        "local_ccy": local_ccy,
        "price_multiplier": "1",
        "coupon_rate": None,
        "coupon_freq": None,
    }


SECURITIES = [
    _equity("EQ_AAPL", "USD"),
    _equity("EQ_MSFT", "USD"),
    _equity("EQ_NVDA", "USD"),
    _equity("EQ_JPM", "USD"),
    _equity("EQ_XOM", "USD"), # Exxon
    _equity("EQ_JNJ", "USD"), 
    _equity("EQ_PG", "USD"),
    _equity("EQ_V", "USD"), # Visa
    _equity("EQ_RY", "CAD"), # Royal Bank of Canada
    _equity("EQ_SAP", "EUR"),
    _bond("BD_UST30", "USD", "0.0425", 2), # US Treasury
    _bond("BD_BUND31", "EUR", "0.0250", 1), # German Bund
    _forward("FX_FWD_EURUSD", "USD"),
    _forward("FX_FWD_USDCAD", "CAD"),
]

# These names have to be in the opening book so later defects have a stable key.
    # securities each portfolio must hold from day one. 
    # Later defects target these exact holdings: 
        # AAPL for the accrued interest defect, 
        # NVDA for the late row, 
        # XOM for the stale price, 
        # the Bund for the missing price, 
        # and the USD/CAD forward for the FX bug. 
    # Forcing them into the opening book guarantees those keys exist.
REQUIRED_OPEN = {
    "P_USD1": ["EQ_AAPL", "EQ_MSFT", "EQ_NVDA"],
    "P_USD2": ["EQ_XOM", "EQ_JPM"],
    "P_EUR1": ["BD_BUND31", "FX_FWD_USDCAD"],
    "P_CAD1": ["BD_UST30"],
}

# The day-5 buy is a cancelled booking, so this pair is not a real holding or a random trade.
# P_USD2 can never hold or trade Microsoft normally.
# It stops the ghost holding from colliding with a real one.
BLOCKED = {("P_USD2", "EQ_MSFT")}

# the booked-in-error trade, 100 Microsoft for P_USD2 on business day 5. 
# The source cancels it later.
ERROR_TRADE = {
    "portfolio_id": "P_USD2",
    "security_id": "EQ_MSFT",
    "bd_index": 5,
    "quantity": 100,
}


# The CAD forward exists only so one non-USD book holds it.
    # the USD/CAD forward can only be held by P_EUR1, the euro account, 
        # so the FX currency bug has exactly one place to show up.
ONLY_HOLDER = {"FX_FWD_USDCAD": "P_EUR1"}

def _calendar():
    # Weekends stay in the table so a date lookup can say "not a business day" without a second source.
    rows = []
    bd_index = 0
    day = date(2026, 11, 2)
    end = date(2026, 11, 13)
    while day <= end:
        is_business_day = day.weekday() < 5
        if is_business_day:
            bd_index += 1
        rows.append({
            "cal_date": day.isoformat(),
            "is_business_day": is_business_day,
            "bd_index": bd_index if is_business_day else None,
        })
        day += timedelta(days=1)
    return rows


CALENDAR = _calendar()
BUSINESS_DATES = [row["cal_date"] for row in CALENDAR if row["is_business_day"]]

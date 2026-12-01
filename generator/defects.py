# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

from decimal import Decimal

from cdc import DUP_DAY3, _load, _stamp_seq
from config import BUSINESS_DATES

def apply_feed_defects(positions_cdc, transactions_cdc, prices, truth_positions, feed):
    # Lagging and accrued-interest edits have to land before the single seq stamp,
    # or the late update would not sit in commit order. The replay copies seq afterwards.
    feed = feed or {}
    if feed.get("lagging_row"):
        positions_cdc, truth_positions = _lagging_row(positions_cdc, truth_positions)
    if feed.get("ai_on_equity"):
        positions_cdc, truth_positions = _ai_on_equity(positions_cdc, truth_positions)
    positions_cdc = _stamp_seq(positions_cdc, "load_ts", "portfolio_id", "security_id", "op")
    if feed.get("dup_cdc_rows"):
        positions_cdc = _dup_cdc_rows(positions_cdc)
    if feed.get("missing_vendor_price"):
        prices = _missing_vendor_price(prices)
    if feed.get("stale_price"):
        prices = _stale_price(prices)
    return positions_cdc, transactions_cdc, prices, truth_positions

def _truth_row(truth_positions, portfolio_id, security_id, as_of):
    for row in truth_positions:
        if row["portfolio_id"] == portfolio_id and row["security_id"] == security_id and row["as_of_date"] == as_of:
            return row
    raise RuntimeError(f"truth position missing for {portfolio_id}/{security_id}/{as_of}")

def _lagging_row(positions_cdc, truth_positions):
    # Truth already includes the late buy. The 17:00 insert was stamped before that trade existed.
    day7, day8 = BUSINESS_DATES[6], BUSINESS_DATES[7]
    truth = _truth_row(truth_positions, "P_USD1", "EQ_NVDA", day7)
    evening = next(
        row for row in positions_cdc
        if row["op"] == "I"
        and row["portfolio_id"] == "P_USD1"
        and row["security_id"] == "EQ_NVDA"
        and row["as_of_date"] == day7
        and row["load_ts"] == _load(day7, "17:00:00")
    )
    evening["quantity"] = f"{Decimal(truth['quantity']) - Decimal('100'):.4f}"
    positions_cdc.append({
        "op": "U",
        "load_ts": _load(day7, "17:05:00"),
        "visible_at": _load(day8, "09:00:00"),
        "portfolio_id": "P_USD1",
        "security_id": "EQ_NVDA",
        "as_of_date": day7,
        "quantity": truth["quantity"],
        "accrued_interest": truth["accrued_interest"],
    })
    print(f"lagging_row: quantity +100 on P_USD1/EQ_NVDA/{day7}, visible_at {_load(day8, '09:00:00')}")
    return positions_cdc, truth_positions

def _ai_on_equity(positions_cdc, truth_positions):
    # Bad source data, so the answer key carries the same accrued interest as the feed.
    day9 = BUSINESS_DATES[8]
    truth = _truth_row(truth_positions, "P_USD1", "EQ_AAPL", day9)
    truth["accrued_interest"] = "125.00"
    for row in positions_cdc:
        if row["portfolio_id"] == "P_USD1" and row["security_id"] == "EQ_AAPL" and row["as_of_date"] == day9:
            row["accrued_interest"] = "125.00"
    print(f"ai_on_equity: accrued_interest 125.00 on P_USD1/EQ_AAPL/{day9}")
    return positions_cdc, truth_positions

def _dup_cdc_rows(positions_cdc):
    # Same cdc_seq as the day-3 insert, so dedupe sees one event delivered twice rather than two events.
    day3, day4 = BUSINESS_DATES[2], BUSINESS_DATES[3]
    replay_at = _load(day4, "08:00:00")
    copies = []
    for portfolio_id, security_id, _bd_index in sorted(DUP_DAY3):
        original = next(
            row for row in positions_cdc
            if row["op"] == "I"
            and row["portfolio_id"] == portfolio_id
            and row["security_id"] == security_id
            and row["as_of_date"] == day3
        )
        copies.append({**original, "load_ts": replay_at, "visible_at": replay_at})
    print(f"dup_cdc_rows: re-delivered 3 day-3 rows at {replay_at} for P_USD1/EQ_AAPL, EQ_MSFT, EQ_NVDA")
    return positions_cdc + copies

def _missing_vendor_price(prices):
    day1 = BUSINESS_DATES[0]
    kept = [row for row in prices if not (row["security_id"] == "BD_BUND31" and row["price_date"] == day1)]
    print(f"missing_vendor_price: removed all vendor prices for BD_BUND31/{day1}")
    return kept

def _stale_price(prices):
    day5 = BUSINESS_DATES[4]
    kept = [row for row in prices if not (row["security_id"] == "EQ_XOM" and row["price_date"] > day5)]
    print(f"stale_price: removed all vendor prices for EQ_XOM after {day5}")
    return kept

# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

import argparse, json
from random import Random

import pandas as pd

from cdc import position_cdc, transaction_cdc
from config import CALENDAR, PORTFOLIOS, SECURITIES, SEED
from defects import apply_feed_defects
from market import reference_market
from truth import build
from warehouse import _fingerprint, connect, upload

# main ties everything together. 
    # It reads the feed switches, 
    # builds the trades and positions with seed 42, 
    # creates the CDC feed, 
    # and uploads all seven tables: 
    #   three reference tables to RAW, two to TRUTH, and the two CDC tables to RAW.
def main():
    # The runner passes --feed. Only the flags set in that JSON change the feed.
    parser = argparse.ArgumentParser()
    parser.add_argument("--feed", default="{}")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    feed = json.loads(args.feed)
    txns, positions = build(Random(SEED), lagging_row=bool(feed.get("lagging_row")))
    hierarchy, prices, rates = reference_market()
    # ai_on_equity still edits the answer key after the book is built. The late trade is already in it.
    positions_cdc, transactions_cdc, prices, positions = apply_feed_defects(
        position_cdc(positions),
        transaction_cdc(txns),
        prices,
        positions,
        feed,
    )
    for txn in txns:
        txn.pop("late_trade", None)  # CDC timing only; the truth trade table does not carry it
    frames = [
        ("RAW.PORTFOLIOS", pd.DataFrame(PORTFOLIOS), "PORTFOLIOS", "RAW"),
        ("RAW.SECURITIES", pd.DataFrame(SECURITIES), "SECURITIES", "RAW"),
        ("RAW.BUSINESS_CALENDAR", pd.DataFrame(CALENDAR), "BUSINESS_CALENDAR", "RAW"),
        ("TRUTH.TRANSACTIONS", pd.DataFrame(txns), "TRANSACTIONS", "TRUTH"),
        ("TRUTH.POSITIONS_EOD", pd.DataFrame(positions), "POSITIONS_EOD", "TRUTH"),
        ("RAW.POSITIONS_CDC", pd.DataFrame(positions_cdc), "POSITIONS_CDC", "RAW"),
        ("RAW.TRANSACTIONS_CDC", pd.DataFrame(transactions_cdc), "TRANSACTIONS_CDC", "RAW"),
        ("RAW.VENDOR_HIERARCHY", pd.DataFrame(hierarchy), "VENDOR_HIERARCHY", "RAW"),
        ("RAW.VENDOR_PRICES", pd.DataFrame(prices), "VENDOR_PRICES", "RAW"),
        ("RAW.FX_RATES", pd.DataFrame(rates), "FX_RATES", "RAW"),
    ]
    if args.check:
        # Hash before upload so two runs can be diffed without reading the tables back.
        for name, frame, _table, _schema in frames:
            _fingerprint(name, frame)
    with connect() as conn:
        for _name, frame, table, schema in frames:
            upload(conn, frame, table, schema)
if __name__ == "__main__":
    main()

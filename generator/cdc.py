# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

from decimal import Decimal
from random import Random

from common import _bd, _next_business_day
from config import BUSINESS_DATES, ERROR_TRADE, SEED

# Hour 7 replays these day-3 inserts with the same cdc_seq. A wrong 17:00 quantity would make that replay a different image.
DUP_DAY3 = {("P_USD1", "EQ_AAPL", 3), ("P_USD1", "EQ_MSFT", 3), ("P_USD1", "EQ_NVDA", 3)}
# These keys are rewritten by a later defect. A random correction on the same key would hide that change.
PROTECTED_KEYS = DUP_DAY3 | {("P_USD1", "EQ_NVDA", 7), ("P_USD2", "EQ_MSFT", 5), ("P_USD1", "EQ_AAPL", 9)}

# _load glues a date and a time together into a load timestamp, like "2026-11-06 17:00:00".
def _load(day, clock):
    return f"{day} {clock}"

# adds 1 to the true quantity. 
    # That's the wrong value sent at 17:00. 
    # It's always different from the truth, so the 08:00 update actually changes something.
def _wrong_qty(qty):
    # The evening image has to differ from truth, or the morning update would not change the key.
    return format(Decimal(qty) + Decimal("1.0000"), "f")

# picks which positions get that wrong-then-corrected treatment. 
    # It skips the protected keys, then randomly picks 5% of the rest. 
    # It uses its own seeded generator, so picking them never changes the truth data and gives the same picks every run.
def _correction_keys(positions):
    eligible = sorted(
        (row["portfolio_id"], row["security_id"], _bd(row["as_of_date"]))
        for row in positions
        if (row["portfolio_id"], row["security_id"], _bd(row["as_of_date"])) not in PROTECTED_KEYS
    )
    # A fresh generator so this sample cannot move the truth book built from SEED.
    rng = Random(SEED)
    count = round(0.05 * len(eligible))
    return set(rng.sample(eligible, count)) if count else set()

def _stamp_seq(rows, *fields):
    rows.sort(key=lambda row: tuple(row[field] for field in fields))
    return [{"cdc_seq": str(seq), **row} for seq, row in enumerate(rows, start=1)]

def position_cdc(positions):
    chosen = _correction_keys(positions)
    rows = []
    for row in positions:
        evening = _load(row["as_of_date"], "17:00:00")
        key = (row["portfolio_id"], row["security_id"], _bd(row["as_of_date"]))
        qty = _wrong_qty(row["quantity"]) if key in chosen else row["quantity"]
        rows.append(_position_row(row, "I", evening, qty))
        if key in chosen:
            rows.append(_position_row(row, "U", _load(_next_business_day(row["as_of_date"]), "08:00:00"), row["quantity"]))
    error_day = BUSINESS_DATES[ERROR_TRADE["bd_index"] - 1]
    error_qty = f"{ERROR_TRADE['quantity']:.4f}"
    error = {"portfolio_id": ERROR_TRADE["portfolio_id"], "security_id": ERROR_TRADE["security_id"], "as_of_date": error_day, "accrued_interest": "0.00"}
    rows.append(_position_row(error, "I", _load(error_day, "17:00:00"), error_qty))
    # The source cancels this booking the next morning, so the feed needs a delete rather than a missing row.
    rows.append(_position_row(error, "D", _load(_next_business_day(error_day), "08:00:00"), error_qty))
    # Seq is stamped once in apply_feed_defects, after the lagging update is in the row set.
    return rows

def _position_row(row, op, load_ts, qty):
    return {
        "op": op, "load_ts": load_ts, "visible_at": load_ts,
        "portfolio_id": row["portfolio_id"], "security_id": row["security_id"], "as_of_date": row["as_of_date"],
        "quantity": qty, "accrued_interest": row["accrued_interest"],
    }

def transaction_cdc(txns):
    rows = []
    for txn in txns:
        if txn.get("late_trade"):
            # Not in the 17:00 batch: it loads five minutes later and cannot be seen until the next morning.
            load_ts = _load(txn["trade_date"], "17:05:00")
            rows.append(_txn_row(txn, "I", load_ts, _load(_next_business_day(txn["trade_date"]), "09:00:00")))
        else:
            rows.append(_txn_row(txn, "I", _load(txn["trade_date"], "17:00:00")))
        if txn["booked_in_error"]:
            rows.append(_txn_row(txn, "D", _load(_next_business_day(txn["trade_date"]), "08:00:00")))
    return _stamp_seq(rows, "load_ts", "txn_id", "op")

def _txn_row(txn, op, load_ts, visible_at=None):
    return {
        "op": op, "load_ts": load_ts, "visible_at": load_ts if visible_at is None else visible_at,
        "txn_id": txn["txn_id"],
        "portfolio_id": txn["portfolio_id"], "security_id": txn["security_id"],
        "trade_date": txn["trade_date"], "quantity": txn["quantity"],
    }

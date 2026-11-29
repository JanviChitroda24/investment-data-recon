# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

import argparse, json, os
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from random import Random

import pandas as pd
import snowflake.connector
from dotenv import load_dotenv
from snowflake.connector.pandas_tools import write_pandas
from config import (
    BLOCKED, BUSINESS_DATES, CALENDAR, ERROR_TRADE, ONLY_HOLDER,
    PORTFOLIOS, REQUIRED_OPEN, SECURITIES, SEED,
)

# Direct runs still need the key path. load_dotenv will not override variables already set by run.py.
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
BY_ID = {row["security_id"]: row for row in SECURITIES}

# Hour 7 replays these day-3 inserts with the same cdc_seq. A wrong 17:00 quantity would make that replay a different image.
DUP_DAY3 = {("P_USD1", "EQ_AAPL", 3), ("P_USD1", "EQ_MSFT", 3), ("P_USD1", "EQ_NVDA", 3)}
# These keys are rewritten by a later defect. A random correction on the same key would hide that change.
PROTECTED_KEYS = DUP_DAY3 | {("P_USD1", "EQ_NVDA", 7), ("P_USD2", "EQ_MSFT", 5), ("P_USD1", "EQ_AAPL", 9)}

@contextmanager
# key-pair connection as in run.py
def connect():
    # Close on the way out, including after a failed upload, so the warehouse session does not linger.
    names = ("ACCOUNT", "USER", "PRIVATE_KEY_PATH", "ROLE", "WAREHOUSE", "DATABASE")
    kwargs = {name.lower(): os.environ[f"SNOWFLAKE_{name}"] for name in names}
    kwargs["private_key_file"] = kwargs.pop("private_key_path")
    conn = snowflake.connector.connect(**kwargs)
    try:
        yield conn
    finally:
        conn.close()

# gatekeeper: it says no to the blocked pair, Every random trade asks tradable first.
def tradable(portfolio_id, security_id):
    holder = ONLY_HOLDER.get(security_id)
    return (portfolio_id, security_id) not in BLOCKED and (holder is None or holder == portfolio_id)

# It picks a random trade size that fits the instrument
    # Stocks: 20 to 200 shares.
    # Bonds: 10,000 to 100,000 in face value.
    # Forwards: 100,000 to 1,000,000 in notional.
def lot(rng, security_id):
    # Face and notional stay on different scales so a bond quantity is not readable as a share count.
    kind = BY_ID[security_id]["asset_class"]
    scale = {"BOND": 10000, "FX_FWD": 100000}.get(kind, 1)
    low, high = (1, 10) if scale > 1 else (20, 200)
    return rng.randint(low, high) * scale

# Accrued interest - the coupon a bond has earned since its last payment that hasn't been paid out yet.
    # Stocks and forwards always get 0.
    # Bonds: Accrued interest = Face × (Coupon rate ÷ Payments per year) × (Days elapsed ÷ Days in period)
def accrued(security_id, qty, as_of):
    sec = BY_ID[security_id]
    if sec["asset_class"] != "BOND":
        return "0.00"
    # Fixed anchors, not a market day-count. Semi-annual bonds split on 1 Jul.
    freq = sec["coupon_freq"]
    start = date(as_of.year, 7, 1) if freq == 2 and as_of.month >= 7 else date(as_of.year, 1, 1)
    end = date(as_of.year + 1, 1, 1) if start.month == 7 or freq == 1 else date(as_of.year, 7, 1)
    elapsed, length = (as_of - start).days, (end - start).days
    raw = Decimal(qty) * Decimal(sec["coupon_rate"]) / Decimal(freq) * Decimal(elapsed) / Decimal(length)
    return format(raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")

# add does two things:
    # Records the trade in the transactions list, which is the history of every buy and sell.
    # Updates the book, a running total of what each portfolio holds right now.
# It gives the trade an ID like T000001 and stores the portfolio, security, date and quantity.
def _add(txns, book, portfolio_id, security_id, trade_date, qty, booked=False):
    txns.append({
        "txn_id": f"T{len(txns) + 1:06d}", "portfolio_id": portfolio_id, "security_id": security_id,
        "trade_date": trade_date, "quantity": f"{qty:.4f}", "booked_in_error": booked,
    })
    # The source cancels the day-5 booking before it strikes positions.
    if not booked:
        key = (portfolio_id, security_id)
        book[key] = book.get(key, 0) + qty


# It makes one random trade for one portfolio on one day. It picks one of three options:
    # 1. **Sell:** about half the time, if the portfolio holds something, it sells part of one holding, but never more than half. So a holding never drops to zero and disappears.
    # 2. **Short:** only for P_USD1, the one portfolio allowed to short. It opens a negative position in something it doesn't already hold, and never a bond.
    # 3. **Buy:** otherwise, it buys a random security that the gatekeeper, tradable, allows.
def _trade(rng, portfolio, trade_date, book, txns):
    pid = portfolio["portfolio_id"]
    held = sorted(sid for (p, sid), qty in book.items() if p == pid and qty > 1)
    universe = [row["security_id"] for row in SECURITIES if tradable(pid, row["security_id"])]
    shortable = [sid for sid in universe if BY_ID[sid]["asset_class"] != "BOND" and not any(p == pid and s == sid and q for (p, s), q in book.items())]
    if held and rng.random() < 0.5:
        sid = rng.choice(held)
        qty = -min(lot(rng, sid), book[(pid, sid)] // 2)  # a full close drops that name from later days
    elif portfolio["shorts_allowed"] and shortable and rng.random() < 0.5:
        sid = rng.choice(shortable)  # a short opens an unheld non-bond; this book must not short a bond or a name it already holds
        qty = -lot(rng, sid)
    else:
        sid = rng.choice(universe); qty = lot(rng, sid)
    _add(txns, book, pid, sid, trade_date, qty)

# Day one, opening buys: 
    # each portfolio buys its required holdings, plus random extras, for six to eight securities in total.
# Every business day: 
    # each portfolio makes zero to two random trades through _trade. 
    # On day five, the error trade gets booked too.
# End of every day: 
    # it snapshots the book and saves each non-zero holding as that day's position, with accrued interest.
def build(rng):
    txns, book, positions = [], {}, []
    for portfolio in PORTFOLIOS:
        pid = portfolio["portfolio_id"]
        must = list(REQUIRED_OPEN[pid])
        pool = [row["security_id"] for row in SECURITIES if row["security_id"] not in must and tradable(pid, row["security_id"])]
        # Five open names across four books and ten days is 200 rows, under the expected band.
        for sid in must + rng.sample(pool, rng.randint(6, 8) - len(must)):
            _add(txns, book, pid, sid, BUSINESS_DATES[0], lot(rng, sid))
    error_day = BUSINESS_DATES[ERROR_TRADE["bd_index"] - 1]
    for trade_date in BUSINESS_DATES:
        for portfolio in PORTFOLIOS:
            for _ in range(rng.randint(0, 2)):
                _trade(rng, portfolio, trade_date, book, txns)
        if trade_date == error_day:
            _add(txns, book, ERROR_TRADE["portfolio_id"], ERROR_TRADE["security_id"], trade_date, ERROR_TRADE["quantity"], True)
        as_of = date.fromisoformat(trade_date)
        for (pid, sid), qty in sorted(book.items()):
            if qty:
                positions.append({"portfolio_id": pid, "security_id": sid, "as_of_date": trade_date, "quantity": f"{qty:.4f}", "accrued_interest": accrued(sid, qty, as_of)})
    msft = [row for row in txns if row["portfolio_id"] == "P_USD2" and row["security_id"] == "EQ_MSFT"]
    held = [row for row in positions if row["portfolio_id"] == "P_USD2" and row["security_id"] == "EQ_MSFT"]
    if held or len(msft) != 1 or not msft[0]["booked_in_error"] or msft[0]["trade_date"] != error_day:
        raise RuntimeError("P_USD2 may trade EQ_MSFT only as the single day-5 error booking")
    return txns, positions

# next_business_day finds the next weekday. 
    # The 08:00 correction for Friday lands on Monday, not Saturday.
def _next_business_day(day):
    # Friday's correction has to land on Monday. A Saturday stamp would not be a business-day load.
    nxt = date.fromisoformat(day) + timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return nxt.isoformat()

# _load glues a date and a time together into a load timestamp, like "2026-11-06 17:00:00".
def _load(day, clock):
    return f"{day} {clock}"

# _bd turns a date into its business-day number, 1 to 10, so keys like "Nvidia day 7" can be matched.
def _bd(day):
    return BUSINESS_DATES.index(day) + 1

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
    return _stamp_seq(rows, "load_ts", "portfolio_id", "security_id", "op")

def _position_row(row, op, load_ts, qty):
    return {
        "op": op, "load_ts": load_ts, "visible_at": load_ts,
        "portfolio_id": row["portfolio_id"], "security_id": row["security_id"], "as_of_date": row["as_of_date"],
        "quantity": qty, "accrued_interest": row["accrued_interest"],
    }

def transaction_cdc(txns):
    rows = []
    for txn in txns:
        rows.append(_txn_row(txn, "I", _load(txn["trade_date"], "17:00:00")))
        if txn["booked_in_error"]:
            rows.append(_txn_row(txn, "D", _load(_next_business_day(txn["trade_date"]), "08:00:00")))
    return _stamp_seq(rows, "load_ts", "txn_id", "op")

def _txn_row(txn, op, load_ts):
    return {
        "op": op, "load_ts": load_ts, "visible_at": load_ts, "txn_id": txn["txn_id"],
        "portfolio_id": txn["portfolio_id"], "security_id": txn["security_id"],
        "trade_date": txn["trade_date"], "quantity": txn["quantity"],
    }

def apply_feed_defects(rows, feed):
    # Hour 7 edits the feed. Leaving the rows untouched keeps the baseline CDC equal to truth plus the fixed corrections.
    return rows

# _cell turns every value into text, because RAW is untyped. 
# True and false become the words true and false. 
# Empty values stay empty, as SQL NULL, not the text "nan". 
# Whole numbers lose the trailing ".0".
def _cell(value):
    # NaN appears where a weekend has no business-day index; it must stay SQL NULL, not the text "nan".
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)

# as_raw applies _cell to every column, 
# and makes the column names uppercase so Snowflake matches them without quotes.
def as_raw(frame):
    # write_pandas quotes identifiers, so a lowercase name would not match unquoted SQL.
    out = frame.copy()
    out.columns = [column.upper() for column in out.columns]
    for column in out.columns:
        out[column] = out[column].map(_cell)
    return out

# upload makes sure the schema exists, then writes one table to Snowflake, replacing it if it's already there. 
# It prints the table name and row count, like the rows=302 you saw.
def upload(conn, frame, table, schema):
    raw = as_raw(frame)
    conn.cursor().execute(f"CREATE SCHEMA IF NOT EXISTS RECON_DB.{schema}")
    write_pandas(conn, raw, table, database="RECON_DB", schema=schema, auto_create_table=True, overwrite=True)
    print(f"RECON_DB.{schema}.{table} rows={len(raw)}")

# main ties everything together. 
    # It reads the feed switches, 
    # builds the trades and positions with seed 42, 
    # creates the CDC feed, 
    # and uploads all seven tables: 
    #   three reference tables to RAW, two to TRUTH, and the two CDC tables to RAW.
def main():
    # The runner passes --feed. Defects are not applied yet, but the argument has to parse so Hour 7 can use it.
    parser = argparse.ArgumentParser()
    parser.add_argument("--feed", default="{}")
    feed = json.loads(parser.parse_args().feed)
    txns, positions = build(Random(SEED))
    rows = apply_feed_defects({
        "positions": position_cdc(positions),
        "transactions": transaction_cdc(txns),
    }, feed)
    with connect() as conn:
        upload(conn, pd.DataFrame(PORTFOLIOS), "PORTFOLIOS", "RAW")
        upload(conn, pd.DataFrame(SECURITIES), "SECURITIES", "RAW")
        upload(conn, pd.DataFrame(CALENDAR), "BUSINESS_CALENDAR", "RAW")
        upload(conn, pd.DataFrame(txns), "TRANSACTIONS", "TRUTH")
        upload(conn, pd.DataFrame(positions), "POSITIONS_EOD", "TRUTH")
        upload(conn, pd.DataFrame(rows["positions"]), "POSITIONS_CDC", "RAW")
        upload(conn, pd.DataFrame(rows["transactions"]), "TRANSACTIONS_CDC", "RAW")
if __name__ == "__main__":
    main()

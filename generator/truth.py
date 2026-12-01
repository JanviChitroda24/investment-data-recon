# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from common import BY_ID, tradable
from config import BUSINESS_DATES, ERROR_TRADE, PORTFOLIOS, REQUIRED_OPEN, SECURITIES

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
def build(rng, lagging_row=False):
    txns, book, positions = [], {}, []
    day7 = BUSINESS_DATES[6]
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
        if lagging_row and trade_date == day7:
            # Fixed size, after today's random trades, so this buy does not draw on the seeded generator.
            _add(txns, book, "P_USD1", "EQ_NVDA", trade_date, 100)
            txns[-1]["late_trade"] = True
        as_of = date.fromisoformat(trade_date)
        for (pid, sid), qty in sorted(book.items()):
            if qty:
                positions.append({"portfolio_id": pid, "security_id": sid, "as_of_date": trade_date, "quantity": f"{qty:.4f}", "accrued_interest": accrued(sid, qty, as_of)})
    msft = [row for row in txns if row["portfolio_id"] == "P_USD2" and row["security_id"] == "EQ_MSFT"]
    held = [row for row in positions if row["portfolio_id"] == "P_USD2" and row["security_id"] == "EQ_MSFT"]
    if held or len(msft) != 1 or not msft[0]["booked_in_error"] or msft[0]["trade_date"] != error_day:
        raise RuntimeError("P_USD2 may trade EQ_MSFT only as the single day-5 error booking")
    return txns, positions

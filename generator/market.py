# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

from decimal import Decimal, ROUND_HALF_UP
from random import Random

from common import _bd, tradable
from config import BUSINESS_DATES, PORTFOLIOS, SECURITIES, SEED

VENDORS = ("VENDOR_A", "VENDOR_B", "VENDOR_C")
RATE_SCALE = Decimal("0.00000001")

def vendor_hierarchy():
    return [{"vendor_id": vendor, "priority": str(rank)} for rank, vendor in enumerate(VENDORS, start=1)]

def _move(rng, width):
    # Stored as Decimal so the same seed cannot change the text of a price between runs.
    return Decimal(str(rng.uniform(-float(width), float(width))))

def _money(value):
    return format(Decimal(value).quantize(RATE_SCALE, rounding=ROUND_HALF_UP), "f")

def _mark_ccys(security_id):
    # A forward is marked in USD and in each holding book's base currency, which may already be USD.
    ccys = {"USD"}
    for portfolio in PORTFOLIOS:
        if tradable(portfolio["portfolio_id"], security_id):
            ccys.add(portfolio["base_ccy"])
    return sorted(ccys)

def _fx_rates(rng):
    # Each cross is derived from the USD pair, and the reverse row is that stored rate's reciprocal.
    usd_cad, usd_eur = Decimal("1.36000000"), Decimal("0.92000000")
    rows, usd_to = [], {}
    for day in BUSINESS_DATES:
        usd_cad = (usd_cad * (1 + _move(rng, "0.002"))).quantize(RATE_SCALE, rounding=ROUND_HALF_UP)
        usd_eur = (usd_eur * (1 + _move(rng, "0.002"))).quantize(RATE_SCALE, rounding=ROUND_HALF_UP)
        pair = {("USD", "CAD"): usd_cad, ("USD", "EUR"): usd_eur}
        pair[("CAD", "USD")] = (Decimal(1) / usd_cad).quantize(RATE_SCALE, rounding=ROUND_HALF_UP)
        pair[("EUR", "USD")] = (Decimal(1) / usd_eur).quantize(RATE_SCALE, rounding=ROUND_HALF_UP)
        pair[("CAD", "EUR")] = (pair[("CAD", "USD")] * usd_eur).quantize(RATE_SCALE, rounding=ROUND_HALF_UP)
        pair[("EUR", "CAD")] = (Decimal(1) / pair[("CAD", "EUR")]).quantize(RATE_SCALE, rounding=ROUND_HALF_UP)
        usd_to[day] = {"CAD": usd_cad, "EUR": usd_eur}
        for (src, dst), rate in sorted(pair.items()):
            rows.append({"rate_date": day, "from_ccy": src, "to_ccy": dst, "rate": format(rate, "f")})
    return rows, usd_to

def _vendor_prices(rng, usd_to):
    base = {}
    for offset, sec in enumerate(SECURITIES):
        kind = sec["asset_class"]
        if kind == "BOND":
            base[sec["security_id"]] = Decimal("98.50000000")
        elif kind == "FX_FWD":
            base[sec["security_id"]] = Decimal("0.02000000")
        else:
            base[sec["security_id"]] = Decimal(40 + offset * 7)
    rows = []
    for sec in SECURITIES:
        sid, kind = sec["security_id"], sec["asset_class"]
        step = "0.001" if kind == "BOND" else "0.005" if kind == "FX_FWD" else "0.01"
        for day in BUSINESS_DATES:
            base[sid] = base[sid] * (1 + _move(rng, step))
            if kind == "BOND":
                base[sid] = min(Decimal("102"), max(Decimal("95"), base[sid]))
            for vendor in VENDORS:
                # Draw even when the row is dropped, so one gap does not reshuffle every later vendor.
                # ±0.09% keeps the widest pair under 0.2%. ±0.1% can land just over that gap.
                jitter = _move(rng, "0.0009")
                if sid == "EQ_AAPL" and _bd(day) == 4 and vendor == "VENDOR_A":
                    # Always absent, including baseline, so the hierarchy fallback has a real gap to catch.
                    continue
                quote = base[sid] * (1 + jitter)
                if kind == "FX_FWD":
                    for ccy in _mark_ccys(sid):
                        rate = Decimal(1) if ccy == "USD" else usd_to[day][ccy]
                        rows.append({"vendor_id": vendor, "security_id": sid, "price_date": day, "price": _money(quote * rate), "price_ccy": ccy})
                else:
                    rows.append({"vendor_id": vendor, "security_id": sid, "price_date": day, "price": _money(quote), "price_ccy": sec["local_ccy"]})
    return rows

def reference_market():
    # Separate stream from the trade builder, so price noise cannot change the truth book.
    rng = Random(SEED)
    rates, usd_to = _fx_rates(rng)
    return vendor_hierarchy(), _vendor_prices(rng, usd_to), rates

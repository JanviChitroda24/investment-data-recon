# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

"""Read-only view of stored recon results. It never runs dbt or writes to Snowflake."""
import json
import os
from pathlib import Path

import pandas as pd
import snowflake.connector
import streamlit as st
from dotenv import load_dotenv

# .env lives next to run.py, one directory above this file.
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

ORDER = ["baseline", "s01", "s02", "s03", "s04", "s05", "s06", "s07", "s08", "s09", "s10"]
CATEGORIES = [
    ("assert_qa_", "Testing the tester"),
    ("warn_raw_", "Raw feed"),
    ("assert_position_", "Positions"),
    ("assert_price_", "Prices"),
    ("assert_mv_", "Market value"),
    ("assert_ai_", "Accrued interest"),
    ("assert_fwd_", "FX forward"),
    ("assert_parallel_", "Parallel run"),
]
CAT_RANK = {label: i for i, (_, label) in enumerate(CATEGORIES)}
CAT_RANK["Other"] = len(CATEGORIES)
# title, type badges, planted sentence, caught-by rows (status, pill, reason)
SCENARIO_INFO = {
    "baseline": {
        "title": "Clean data",
        "types": [],
        "planted": "Nothing planted.",
        "caught": [("pass", "All tests pass", "All 20 tests pass, proving there are no false positives.")],
    },
    "s01": {
        "title": "Duplicate CDC",
        "types": ["FEED"],
        "planted": "3 CDC rows replayed with the same cdc_seq.",
        "caught": [("warn", "warn_raw_duplicate_cdc_deliveries", "Raw feed has repeated cdc_seq; the platform dedupes, so it's a warning only.")],
    },
    "s02": {
        "title": "No dedupe",
        "types": ["FEED", "MODEL"],
        "planted": "Duplicate rows plus platform dedupe disabled.",
        "caught": [
            ("fail", "assert_position_unique_key", "Same key appears twice in core."),
            ("fail", "assert_position_completeness", "Row count per date exceeds QA."),
            ("fail", "assert_position_roll_forward", "Duplicated qty breaks prev + net txns = today."),
            ("fail", "assert_position_source_eq_core", "Core quantities differ from QA rebuild."),
            ("warn", "warn_raw_duplicate_cdc_deliveries", "Duplicates exist in raw."),
        ],
    },
    "s03": {
        "title": "Ignore deletes",
        "types": ["MODEL"],
        "planted": "Platform ignores op='D', so the ghost MSFT survives.",
        "caught": [
            ("fail", "assert_position_completeness", "One extra row vs QA."),
            ("fail", "assert_position_roll_forward", "Ghost qty has no transaction behind it."),
            ("fail", "assert_position_source_eq_core", "Orphan row in core."),
        ],
    },
    "s04": {
        "title": "Missing price",
        "types": ["FEED"],
        "planted": "Vendor price removed for a held security.",
        "caught": [("fail", "assert_price_not_missing", "Valued position has no selected price.")],
    },
    "s05": {
        "title": "Stale price",
        "types": ["FEED"],
        "planted": "Vendor stops updating a price.",
        "caught": [("fail", "assert_price_not_stale", "price_date older than allowed business days.")],
    },
    "s06": {
        "title": "Trading currency",
        "types": ["MODEL"],
        "planted": "FX forward priced in trading ccy (USD) instead of base.",
        "caught": [
            ("fail", "assert_fwd_price_source_and_ccy", "Forward must be priced in portfolio base ccy."),
            ("fail", "assert_price_currency_correct", "Price currency doesn't match the expected one."),
        ],
    },
    "s07": {
        "title": "AI on equity",
        "types": ["FEED"],
        "planted": "Accrued interest put on an equity.",
        "caught": [("fail", "assert_ai_zero_for_non_bonds", "Only bonds can carry accrued interest. (Recon says MATCH because both lineages copy the feed.)")],
    },
    "s08": {
        "title": "Naive incremental",
        "types": ["FEED", "MODEL"],
        "planted": "Late trade plus a strict watermark in the incremental model.",
        "caught": [("fail", "assert_parallel_run_no_diff", "Incremental misses the late row (NVDA 49 vs 149) and the ghost delete.")],
    },
    "s09": {
        "title": "Dropped delete",
        "types": ["MODEL"],
        "planted": "Incremental drops deletes instead of tombstoning.",
        "caught": [("fail", "assert_parallel_run_no_diff", "Ghost MSFT stays in incremental gold.")],
    },
    "s10": {
        "title": "Fixed incremental",
        "types": ["FEED"],
        "planted": "Same late trade, but a 24h lookback plus tombstones.",
        "caught": [("pass", "All tests pass", "The fix is proven, parallel diff = 0.")],
    },
}
SRC_TGT = [
    "PORTFOLIO_ID", "SECURITY_ID", "AS_OF_DATE", "ASSET_CLASS", "BREAK_TYPE",
    "SRC_QTY", "TGT_QTY", "SRC_PRICE", "TGT_PRICE", "SRC_CCY", "TGT_CCY",
    "SRC_MV", "TGT_MV", "SRC_AI", "TGT_AI",
]
PAIRS = [
    ("SRC_QTY", "TGT_QTY"), ("SRC_PRICE", "TGT_PRICE"), ("SRC_CCY", "TGT_CCY"),
    ("SRC_MV", "TGT_MV"), ("SRC_AI", "TGT_AI"),
]
def _bg(color):
    return f"background-color: {color}"


RED, YELLOW, GREEN, GREY = _bg("#f4c7c3"), _bg("#ffe599"), _bg("#b7e1cd"), _bg("#eeeeee")
ORANGE, PURPLE, PINK, AMBER, LIGHT = _bg("#f9cb9c"), _bg("#d5a6e6"), _bg("#f4cccc"), _bg("#ffe6b3"), _bg("#f8d0d0")
STATUS_FILL = {"fail": RED, "warn": YELLOW, "pass": GREEN}
BREAK_FILL = {
    "MISSING_IN_TARGET": RED, "ORPHAN_IN_TARGET": RED, "QTY_BREAK": ORANGE,
    "FX_CURRENCY_MISMATCH": PURPLE, "PRICE_BREAK": PINK, "MV_BREAK": PINK, "AI_BREAK": PINK,
    "STALE_PRICE": AMBER,
}
LAYER_FILL = {"RAW (feed)": AMBER, "STAGING": ORANGE, "INTERMEDIATE": RED, "CORE": PURPLE}


def _short(name):
    return "baseline" if name == "baseline" else str(name).split("_", 1)[0]


def _category(name):
    return next((label for prefix, label in CATEGORIES if str(name).startswith(prefix)), "Other")


def _status_color(value):
    # A blank cell is a test that did not run for that scenario.
    return STATUS_FILL.get(value, GREY if pd.isna(value) else "")


def _differs(left, right):
    # A null on one side is a difference. Two nulls are the same value.
    return not (pd.isna(left) and pd.isna(right)) and (pd.isna(left) or pd.isna(right) or left != right)


def _paint_recon(row):
    styles = pd.Series("", index=row.index)
    styles["BREAK_TYPE"] = BREAK_FILL.get(row["BREAK_TYPE"], "")
    for left, right in PAIRS:
        if left in row.index and _differs(row[left], row[right]):
            styles[left] = styles[right] = LIGHT
    return styles


def _paint_layer(row):
    styles = pd.Series("", index=row.index)
    styles["BREAK_TYPE"] = BREAK_FILL.get(row["BREAK_TYPE"], "")
    styles["FIRST_BREAK_LAYER"] = LAYER_FILL.get(row["FIRST_BREAK_LAYER"], "")
    return styles


def _matrix(results):
    # Worst status wins when the same test was stored twice for one scenario.
    ranked = results.assign(
        SHORT=results["SCENARIO"].map(_short),
        _r=results["STATUS"].map({"fail": 0, "warn": 1, "pass": 2}),
    )
    slim = ranked.sort_values("_r").drop_duplicates(["TEST_NAME", "SHORT"])
    wide = slim.pivot(index="TEST_NAME", columns="SHORT", values="STATUS").reindex(columns=ORDER)
    out = wide.reset_index()
    out["Category"] = out["TEST_NAME"].map(_category)
    out["_ord"] = out["Category"].map(CAT_RANK)
    out = out.sort_values(["_ord", "TEST_NAME"]).drop(columns="_ord")
    out = out.rename(columns={"TEST_NAME": "Test"})
    return out[["Category", "Test", *ORDER]]


@st.cache_data(ttl=600)
def query(sql, scenario=None, test_name=None):
    # Selects only. The database name is checked because it is interpolated.
    database = os.environ["SNOWFLAKE_DATABASE"]
    if not database.replace("_", "").isalnum():
        raise ValueError("unsafe database name")
    params = {k: v for k, v in (("scenario", scenario), ("test_name", test_name)) if v is not None}
    conn = snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        private_key_file=os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"],
        role=os.environ["SNOWFLAKE_ROLE"],
        warehouse=os.environ["SNOWFLAKE_WAREHOUSE"],
        database=database,
    )
    try:
        cur = conn.cursor()
        cur.execute(sql.format(db=database), params or None)
        return pd.DataFrame(cur.fetchall(), columns=[item[0] for item in cur.description])
    finally:
        conn.close()


def flatten(frame):
    records = []
    for value in frame["ROW_DATA"]:
        if isinstance(value, str):
            value = json.loads(value)
        records.append(value or {})
    return pd.DataFrame(records)


_CARD_CSS = """<style>
:root {
  --card-bg:#ffffff; --card-border:#e6e6e6; --body:#222; --reason:#555; --label:#888;
  --shadow:0 1px 3px rgba(0,0,0,0.06);
  --fail-bg:#fdecea; --fail-fg:#b71c1c; --warn-bg:#fff8e1; --warn-fg:#8d6e00;
  --pass-bg:#e8f5e9; --pass-fg:#2e7d32;
  --feed-bg:#fff3e0; --feed-fg:#e65100; --model-bg:#f3e5f5; --model-fg:#6a1b9a;
  --none-bg:#eeeeee; --none-fg:#616161;
  --strip-ok:#2e7d32; --strip-warn:#f9a825; --strip-bad:#c62828;
}
@media (prefers-color-scheme: dark) {
  :root { --card-bg:#1e1e1e; --card-border:#333; --body:#ddd; --reason:#bbb; --label:#999; }
}
.recon-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); gap:14px; align-items:start; }
.recon-card { background:var(--card-bg); color:var(--body); border:1px solid var(--card-border); border-radius:10px; overflow:hidden; box-shadow:var(--shadow); padding:12px 14px; }
.recon-card.ok { border-top:4px solid var(--strip-ok); }
.recon-card.warn { border-top:4px solid var(--strip-warn); }
.recon-card.bad { border-top:4px solid var(--strip-bad); }
.card-head { display:flex; justify-content:space-between; align-items:center; gap:8px; }
.card-title { font-size:15px; font-weight:600; line-height:1.3; }
.badges { display:flex; gap:4px; flex-shrink:0; }
.badge { font-size:10.5px; font-weight:700; padding:2px 6px; border-radius:999px; }
.badge.feed { background:var(--feed-bg); color:var(--feed-fg); }
.badge.model { background:var(--model-bg); color:var(--model-fg); }
.badge.none { background:var(--none-bg); color:var(--none-fg); }
.card-label { font-size:11px; text-transform:uppercase; letter-spacing:0.04em; color:var(--label); margin:8px 0 3px; }
.card-body, .reason { font-size:13px; line-height:1.35; }
.reason { color:var(--reason); }
.test-row { display:flex; flex-wrap:wrap; align-items:baseline; gap:6px; }
.test-row + .test-row { margin-top:6px; }
.pill { font-size:11.5px; padding:2px 8px; border-radius:999px; font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; white-space:nowrap; }
.pill.fail { background:var(--fail-bg); color:var(--fail-fg); }
.pill.warn { background:var(--warn-bg); color:var(--warn-fg); }
.pill.pass { background:var(--pass-bg); color:var(--pass-fg); }
</style>"""


def _scenario_card(key):
    info = SCENARIO_INFO[key]
    kind = "ok" if key in ("baseline", "s10") else "warn" if key == "s01" else "bad"
    badges = "".join(
        f'<span class="badge {name.lower()}">{name}</span>' for name in (info["types"] or ["NONE"])
    )
    caught = "".join(
        f'<div class="test-row"><span class="pill {status}">{label}</span><span class="reason">{reason}</span></div>'
        for status, label, reason in info["caught"]
    )
    return (
        f'<article class="recon-card {kind}">'
        f'<div class="card-head"><div class="card-title">{key} · {info["title"]}</div><div class="badges">{badges}</div></div>'
        f'<div class="card-label">What\'s planted</div><div class="card-body">{info["planted"]}</div>'
        f'<div class="card-label">Caught by</div>{caught}</article>'
    )


st.set_page_config(page_title="Recon demo", layout="wide")
st.title("Recon results")
view = st.sidebar.radio("View", ["All scenarios", "Scenario detail"])

if view == "All scenarios":
    results = query("SELECT scenario, test_name, status FROM {db}.RESULTS.TEST_RESULTS")
    if results.empty:
        st.write("No test results.")
    else:
        grid = _matrix(results)
        st.dataframe(
            grid.style.map(_status_color).format(na_rep="").hide(axis="index"),
            use_container_width=True,
        )
    cards = "".join(_scenario_card(key) for key in ORDER)
    st.markdown(_CARD_CSS + f'<div class="recon-grid">{cards}</div>', unsafe_allow_html=True)
else:
    names = query("SELECT scenario FROM {db}.RESULTS.SCENARIOS ORDER BY scenario")["SCENARIO"].tolist()
    if not names:
        st.write("No scenarios stored.")
        st.stop()
    picked = names.index("baseline") if "baseline" in names else 0
    choice = st.sidebar.selectbox("Scenario", names, index=picked)
    tests, recon, layers, parallel = st.tabs(["Tests", "Recon", "Layer trace", "Parallel run"])

    with tests:
        detail = query(
            "SELECT test_name, status, failures FROM {db}.RESULTS.TEST_RESULTS "
            "WHERE scenario = %(scenario)s ORDER BY test_name",
            choice,
        )
        detail = detail.assign(_r=detail["STATUS"].map({"fail": 0, "warn": 1, "pass": 2}))
        detail = detail.sort_values(["_r", "TEST_NAME"], na_position="last").drop(columns="_r")
        st.dataframe(detail.style.map(_status_color, subset=["STATUS"]), use_container_width=True)
        flagged = detail.loc[detail["STATUS"].isin(["fail", "warn"])]
        if flagged.empty:
            st.write("No failed tests.")
        else:
            options = list(zip(flagged["TEST_NAME"], flagged["STATUS"]))
            chosen = st.selectbox("Failed test", options, format_func=lambda item: f"{item[0]} ({item[1]})")
            rows = query(
                "SELECT row_data FROM {db}.RESULTS.TEST_FAILURE_ROWS "
                "WHERE scenario = %(scenario)s AND test_name = %(test_name)s",
                choice,
                chosen[0],
            )
            st.dataframe(flatten(rows) if not rows.empty else rows, use_container_width=True)

    with recon:
        book = query("SELECT * FROM {db}.RESULTS.RECON_BREAKS WHERE scenario = %(scenario)s", choice)
        broken = book[book["BREAK_TYPE"] != "MATCH"] if not book.empty else book
        if broken.empty:
            st.write("No breaks.")
        else:
            counts = broken.groupby(["BREAK_TYPE", "ASSET_CLASS"], dropna=False).size().unstack(fill_value=0)
            st.bar_chart(counts)
            show = broken[[col for col in SRC_TGT if col in broken.columns]]
            st.dataframe(show.style.apply(_paint_recon, axis=1), use_container_width=True)

    with layers:
        trace = query(
            "SELECT portfolio_id, security_id, as_of_date, break_type, first_break_layer, evidence "
            "FROM {db}.RESULTS.LAYER_TRACE WHERE scenario = %(scenario)s ORDER BY break_type",
            choice,
        )
        st.dataframe(trace.style.apply(_paint_layer, axis=1), use_container_width=True)

    with parallel:
        ran = query(
            "SELECT test_name FROM {db}.RESULTS.TEST_RESULTS "
            "WHERE scenario = %(scenario)s AND test_name = 'assert_parallel_run_no_diff'",
            choice,
        )
        if ran.empty:
            st.write("No parallel run in this scenario (only baseline, s08, s09, s10)")
        else:
            diff = query("SELECT * FROM {db}.RESULTS.PARALLEL_DIFF WHERE scenario = %(scenario)s", choice)
            if diff.empty:
                st.write("Incremental equals full refresh")
            else:
                st.dataframe(diff.drop(columns=["SCENARIO"], errors="ignore"), use_container_width=True)

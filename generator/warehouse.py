# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

import hashlib, os
from contextlib import contextmanager

import pandas as pd
import snowflake.connector
from dotenv import load_dotenv
from snowflake.connector.pandas_tools import write_pandas

# Direct runs still need the key path. load_dotenv will not override variables already set by run.py.
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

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

def _fingerprint(name, frame):
    raw = as_raw(frame).sort_values(list(as_raw(frame).columns), kind="mergesort", na_position="last")
    digest = hashlib.md5(raw.to_csv(index=False, lineterminator="\n").encode("utf-8")).hexdigest()
    print(f"{name} {digest}")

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

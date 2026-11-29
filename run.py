# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

"""dbt reads env_var() from the process and never loads .env itself."""
import argparse, json, os, subprocess, sys
from contextlib import contextmanager

import snowflake.connector
import yaml
from dotenv import load_dotenv
from snowflake.connector.errors import ProgrammingError

# .env, profiles.yml, and --profiles-dir . live next to this file, not the caller's cwd.
os.chdir(os.path.dirname(os.path.abspath(__file__)))
load_dotenv()


def run(cmd):
    # A list, not a shell string, so JSON vars survive on both macOS and Windows.
    print("$", " ".join(cmd))
    subprocess.run(cmd, check=True)


def dbt(args):
    run(["dbt", *args, "--profiles-dir", "."])


@contextmanager
def connect():
    # Close on the way out, including after a failed query, so the warehouse session does not linger.
    conn = snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        private_key_file=os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"],
        role=os.environ["SNOWFLAKE_ROLE"],
        warehouse=os.environ["SNOWFLAKE_WAREHOUSE"],
        database=os.environ["SNOWFLAKE_DATABASE"],
    )
    try:
        yield conn
    finally:
        conn.close()


def scenario_sections(name):
    # A scenario replaces only the keys it sets; every other default stays.
    with open("defects.yml", encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)
    chosen = cfg["scenarios"].get(name)
    if chosen is None:
        raise SystemExit(f"unknown scenario: {name}")
    chosen = chosen or {}
    return (
        {**cfg["feed"], **(chosen.get("feed") or {})},
        {**cfg["model"], **(chosen.get("model") or {})},
    )


def generate(name):
    feed, _model = scenario_sections(name)
    run([sys.executable, "generator/generate.py", "--feed", json.dumps(feed)])


def build(name):
    _feed, model = scenario_sections(name)
    dbt(["build", "--exclude", "tag:parallel_run", "--vars", json.dumps(model)])


def parallel(name):
    scenario_sections(name)  # reject a bad name now; the run itself is Hour 12
    print(f"parallel --scenario {name}: deferred to Hour 12")


def summary():
    # The database name is interpolated into SQL, so reject anything that is not an identifier.
    database = os.environ["SNOWFLAKE_DATABASE"]
    if not database.replace("_", "").isalnum():
        raise SystemExit("refusing to interpolate an unsafe identifier")
    statements = [
        f"SELECT break_type, asset_class, COUNT(*) AS n FROM {database}.DEV_RECON.RECON_BREAKS GROUP BY 1, 2 ORDER BY 1, 2",
        f"SELECT first_break_layer, COUNT(*) AS n FROM {database}.DEV_RECON.RECON_LAYER_TRACE GROUP BY 1 ORDER BY 1",
    ]
    with connect() as conn, conn.cursor() as cur:
        for sql in statements:
            print("$", sql)
            try:
                cur.execute(sql)
            except ProgrammingError as exc:
                # These tables appear only after the recon models exist.
                if exc.errno == 2003 or "does not exist" in str(exc):
                    print("no tables yet")
                    continue
                raise
            for row in cur.fetchall():
                print("\t".join(str(col) for col in row))


def demo():
    generate("demo")
    build("demo")
    parallel("demo")
    summary()


def main():
    parser = argparse.ArgumentParser(description="Recon harness task runner")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("generate", "build", "parallel"):
        sub.add_parser(name).add_argument("--scenario", required=True)
    for name in ("summary", "demo", "clean"):
        sub.add_parser(name)
    sub.add_parser("dbt").add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.command == "clean":
        dbt(["clean"])  # local target/ and dbt_packages/ only; Snowflake schemas stay
    elif args.command == "dbt":
        dbt(args.args)
    elif args.command in ("summary", "demo"):
        {"summary": summary, "demo": demo}[args.command]()
    else:
        {"generate": generate, "build": build, "parallel": parallel}[args.command](args.scenario)


if __name__ == "__main__":
    main()

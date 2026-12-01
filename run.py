# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

"""dbt reads env_var() from the process and never loads .env itself."""
import argparse, json, os, subprocess, sys, time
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


def _failed_test_count():
    # dbt already printed each failure. This is only the fail count from that invocation.
    try:
        with open(os.path.join("target", "run_results.json"), encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return 0
    return sum(1 for row in payload.get("results", []) if row.get("status") == "fail")


def build(name):
    # Run every model first. A failing test must not stop recon_breaks from being built.
    _feed, model = scenario_sections(name)
    flags = ["--exclude", "tag:parallel_run", "--vars", json.dumps(model)]
    dbt(["run", *flags])
    try:
        dbt(["test", *flags])
    except subprocess.CalledProcessError:
        n = _failed_test_count()
        if n == 0:
            raise
        print(f"{n} test failures (see above)")


def parallel(name):
    # Each distinct visible_at is one arrival. The first rebuilds silver; later ones merge.
    _feed, model = scenario_sections(name)
    database = os.environ["SNOWFLAKE_DATABASE"]
    if not database.replace("_", "").isalnum():
        raise SystemExit("refusing to interpolate an unsafe identifier")
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            f"SELECT DISTINCT visible_at FROM {database}.RAW.POSITIONS_CDC ORDER BY 1"
        )
        run_times = [row[0] for row in cur.fetchall() if row[0] is not None]
    if not run_times:
        raise SystemExit("no CDC run times in RAW.POSITIONS_CDC")

    def cutoff_text(value):
        # Raw stores the timestamp as text. A datetime still has to become text for JSON --vars.
        return value.strftime("%Y-%m-%d %H:%M:%S") if hasattr(value, "strftime") else str(value)

    mode = model["incr_mode"]
    for index, visible_at in enumerate(run_times):
        cutoff = cutoff_text(visible_at)
        cmd = ["run", "-s", "stg_positions_cdc", "int_positions_latest_incr"]
        if index == 0:
            # A leftover silver table from another scenario would otherwise survive the merge.
            cmd.append("--full-refresh")
        cmd.extend(["--vars", json.dumps({**model, "run_cutoff_ts": cutoff})])
        started = time.perf_counter()
        dbt(cmd)
        elapsed = time.perf_counter() - started
        with connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT COUNT(*) FROM {database}.DEV_INTERMEDIATE.INT_POSITIONS_LATEST_INCR"
            )
            rows = cur.fetchone()[0]
        print(f"{cutoff}  mode={mode}  rows={rows}  elapsed_s={elapsed:.1f}")
    # Gold drops tombstones only after silver has seen the last arrival. QA uses that same cutoff.
    last = cutoff_text(run_times[-1])
    final_vars = json.dumps({**model, "run_cutoff_ts": last})
    dbt([
        "run", "-s", "core_positions_incr", "+core_positions", "+qa_expected_positions",
        "--vars", final_vars,
    ])
    dbt(["run", "-s", "recon_parallel_run_diff", "--vars", final_vars])
    try:
        dbt(["test", "-s", "tag:parallel_run", "--vars", final_vars])
    except subprocess.CalledProcessError:
        # Naive mode is expected to differ. The count below is the finding either way.
        pass
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            f"SELECT COUNT(*) FROM {database}.DEV_RECON.RECON_PARALLEL_RUN_DIFF"
        )
        diff_rows = cur.fetchone()[0]
    print(f"parallel run: {diff_rows} diff rows")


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

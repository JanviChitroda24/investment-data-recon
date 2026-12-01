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


def _load_run_results():
    # The file is the dbt invocation that just finished, so a later run does not mix in.
    try:
        with open(os.path.join("target", "run_results.json"), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}


def _test_name(unique_id):
    # unique_id is test.<project>.<name>; the table should show the test name.
    if not unique_id or not str(unique_id).startswith("test."):
        return ""
    return unique_id.split(".", 2)[-1]


def _test_results():
    failed, warned, seen = set(), set(), set()
    for row in _load_run_results().get("results", []):
        name = _test_name(row.get("unique_id"))
        if not name:
            continue
        seen.add(name)
        if row.get("status") == "fail":
            failed.add(name)
        elif row.get("status") == "warn":
            warned.add(name)
    return failed, warned, seen


def _failed_test_count():
    # dbt already printed each failure. This is only the fail count from that invocation.
    failed, _warned, _seen = _test_results()
    return len(failed)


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


def _scenario_catalog(only):
    # Demo stacks several defects, so it is not a row in the one-defect matrix.
    with open("defects.yml", encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)
    names = [name for name in cfg["scenarios"] if name != "demo"]
    if only:
        wanted = [part.strip() for part in only.split(",") if part.strip()]
        unknown = [name for name in wanted if name not in cfg["scenarios"]]
        if unknown:
            raise SystemExit(f"unknown scenario: {', '.join(unknown)}")
        names = [name for name in names if name in wanted]
    if not names:
        raise SystemExit("no scenarios to run")
    defaults = {"feed": cfg["feed"], "model": cfg["model"]}
    return [(name, cfg["scenarios"][name] or {}) for name in names], defaults


def _flag_changes(section, defaults):
    # A flag that repeats the default did not plant a defect. s10 sets incr_mode: fixed, which is already the default.
    section = section or {}
    return {key: value for key, value in section.items() if defaults.get(key) != value}


def _defect_kind(chosen, defaults):
    feed_on = bool(_flag_changes(chosen.get("feed"), defaults["feed"]))
    model_on = bool(_flag_changes(chosen.get("model"), defaults["model"]))
    if feed_on and model_on:
        return "feed, model"
    if feed_on:
        return "feed"
    if model_on:
        return "model"
    return "—"


def _cell(values):
    return ", ".join(values) if values else "—"


def _recon_findings():
    # The database name is interpolated into SQL, so reject anything that is not an identifier.
    database = os.environ["SNOWFLAKE_DATABASE"]
    if not database.replace("_", "").isalnum():
        raise SystemExit("refusing to interpolate an unsafe identifier")
    statements = [
        f"SELECT DISTINCT break_type FROM {database}.DEV_RECON.RECON_BREAKS WHERE break_type <> 'MATCH' ORDER BY 1",
        f"SELECT DISTINCT first_break_layer FROM {database}.DEV_RECON.RECON_LAYER_TRACE ORDER BY 1",
    ]
    found = []
    with connect() as conn, conn.cursor() as cur:
        for sql in statements:
            print("$", sql)
            try:
                cur.execute(sql)
            except ProgrammingError as exc:
                if exc.errno == 2003 or "does not exist" in str(exc):
                    found.append([])
                    continue
                raise
            found.append([row[0] for row in cur.fetchall() if row[0] is not None])
    return found


def _write_matrix(rows, baseline_tests, baseline_failures):
    os.makedirs("docs", exist_ok=True)
    lines = [
        "<!--",
        "Author: Janvi Chitroda",
        "Copyright (c) 2026 Janvi Chitroda. All rights reserved.",
        "Project: Investment Data Recon — Portfolio",
        "Unauthorized copying or redistribution of this content is prohibited.",
        "-->",
        "",
        "| Scenario | Defect type (feed/model) | Tests failed | Warnings | Recon break types | First layer |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    if baseline_tests is None:
        lines.append("Baseline: not included in this run.")
    else:
        lines.append(f"Baseline: {baseline_tests} tests, {baseline_failures} failures.")
    lines.append("")
    with open(os.path.join("docs", "detection_matrix.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


def _safe_ident(name):
    # The database name, schemas, and test tables are interpolated into SQL.
    if not str(name).replace("_", "").isalnum():
        raise SystemExit("refusing to interpolate an unsafe identifier")
    return str(name)


def _database():
    return _safe_ident(os.environ["SNOWFLAKE_DATABASE"])


def _sql(cur, sql, params=None):
    print("$", sql)
    cur.execute(sql, params)


def _prepare_results():
    # CREATE OR REPLACE empties the table. The copied tables take their columns from dev, so src.* cannot drift.
    database = _database()
    explicit = {
        "TEST_RESULTS": """(
            scenario VARCHAR, test_name VARCHAR, status VARCHAR,
            failures NUMBER, run_at TIMESTAMP_NTZ
        )""",
        "TEST_FAILURE_ROWS": "(scenario VARCHAR, test_name VARCHAR, row_data VARIANT)",
        "SCENARIOS": "(scenario VARCHAR, defect_type VARCHAR, feed_flags VARIANT, model_flags VARIANT)",
    }
    copied = {
        "RECON_BREAKS": "RECON_BREAKS",
        "LAYER_TRACE": "RECON_LAYER_TRACE",
        "PARALLEL_DIFF": "RECON_PARALLEL_RUN_DIFF",
    }
    with connect() as conn, conn.cursor() as cur:
        _sql(cur, f"CREATE SCHEMA IF NOT EXISTS {database}.RESULTS")
        for table, columns in explicit.items():
            _sql(cur, f"CREATE OR REPLACE TABLE {database}.RESULTS.{_safe_ident(table)} {columns}")
        for table, source in copied.items():
            _sql(
                cur,
                f"CREATE OR REPLACE TABLE {database}.RESULTS.{_safe_ident(table)} AS "
                f"SELECT NULL::VARCHAR AS scenario, * "
                f"FROM {database}.DEV_RECON.{_safe_ident(source)} WHERE FALSE",
            )


def _persist_test_results(scenario):
    # Called before the next dbt command, because that command replaces run_results.json.
    payload = _load_run_results()
    generated = (payload.get("metadata") or {}).get("generated_at") or ""
    run_at = generated.replace("T", " ").replace("Z", "")[:19] or None
    rows = []
    for row in payload.get("results", []):
        name = _test_name(row.get("unique_id"))
        if not name:
            continue
        rows.append({
            "scenario": scenario,
            "test_name": name,
            "status": row.get("status"),
            "failures": row.get("failures"),
            "run_at": run_at,
        })
    if not rows:
        return
    database = _database()
    sql = (
        f"INSERT INTO {database}.RESULTS.TEST_RESULTS "
        "(scenario, test_name, status, failures, run_at) "
        "SELECT %(scenario)s, %(test_name)s, %(status)s, %(failures)s, "
        "TO_TIMESTAMP_NTZ(%(run_at)s)"
    )
    with connect() as conn, conn.cursor() as cur:
        for params in rows:
            _sql(cur, sql, params)


def _persist_failure_rows(scenario, test_names):
    # store_failures writes one table per test under the DEV_TEST_FAILURES custom schema.
    database = _database()
    sql_template = (
        "INSERT INTO {database}.RESULTS.TEST_FAILURE_ROWS (scenario, test_name, row_data) "
        "SELECT %(scenario)s, %(test_name)s, OBJECT_CONSTRUCT(*) "
        "FROM {database}.DEV_TEST_FAILURES.{table}"
    )
    with connect() as conn, conn.cursor() as cur:
        for test_name in sorted(test_names):
            sql = sql_template.format(
                database=database,
                table=_safe_ident(test_name),
            )
            try:
                _sql(cur, sql, {"scenario": scenario, "test_name": test_name})
            except ProgrammingError as exc:
                if exc.errno == 2003 or "does not exist" in str(exc):
                    print(f"no failure rows for {test_name}")
                    continue
                raise


def _persist_copy(target, source_schema, source_table, scenario):
    database = _database()
    sql = (
        f"INSERT INTO {database}.RESULTS.{_safe_ident(target)} "
        f"SELECT %(scenario)s, src.* "
        f"FROM {database}.{_safe_ident(source_schema)}.{_safe_ident(source_table)} src"
    )
    with connect() as conn, conn.cursor() as cur:
        _sql(cur, sql, {"scenario": scenario})


def _persist_scenario(scenario, chosen, kind):
    database = _database()
    sql = (
        f"INSERT INTO {database}.RESULTS.SCENARIOS "
        "(scenario, defect_type, feed_flags, model_flags) "
        "SELECT %(scenario)s, %(defect_type)s, PARSE_JSON(%(feed_flags)s), PARSE_JSON(%(model_flags)s)"
    )
    with connect() as conn, conn.cursor() as cur:
        _sql(cur, sql, {
            "scenario": scenario,
            "defect_type": kind,
            "feed_flags": json.dumps(chosen.get("feed") or {}),
            "model_flags": json.dumps(chosen.get("model") or {}),
        })


def _capture_test_batch(scenario):
    failed, warned, seen = _test_results()
    _persist_test_results(scenario)
    _persist_failure_rows(scenario, failed | warned)
    return failed, warned, seen


def matrix(only=""):
    entries, defaults = _scenario_catalog(only)
    _prepare_results()
    rows = []
    baseline_tests = None
    baseline_failures = None
    for name, chosen in entries:
        started = time.perf_counter()
        generate(name)
        build(name)
        failed, warned, seen = _capture_test_batch(name)
        # Baseline, and any scenario that chooses an incremental mode, also has a parallel-run test.
        ran_parallel = name == "baseline" or "incr_mode" in (chosen.get("model") or {})
        if ran_parallel:
            parallel(name)
            more_failed, more_warned, more_seen = _capture_test_batch(name)
            failed |= more_failed
            warned |= more_warned
            seen |= more_seen
            _persist_copy("PARALLEL_DIFF", "DEV_RECON", "RECON_PARALLEL_RUN_DIFF", name)
        _persist_copy("RECON_BREAKS", "DEV_RECON", "RECON_BREAKS", name)
        _persist_copy("LAYER_TRACE", "DEV_RECON", "RECON_LAYER_TRACE", name)
        kind = _defect_kind(chosen, defaults)
        _persist_scenario(name, chosen, kind)
        breaks, layers = _recon_findings()
        # A feed defect that both lineages copy faithfully never shows up as a recon break.
        feed_on = bool(_flag_changes(chosen.get("feed"), defaults["feed"]))
        model_on = bool(_flag_changes(chosen.get("model"), defaults["model"]))
        if not breaks and feed_on and not model_on:
            layers = ["RAW (feed)"]
        rows.append([
            name,
            kind,
            _cell(sorted(failed)),
            _cell(sorted(warned)),
            _cell(breaks),
            _cell(layers),
        ])
        if name == "baseline":
            baseline_tests = len(seen)
            baseline_failures = len(failed)
        print(f"{name}  elapsed_s={time.perf_counter() - started:.1f}")
    _write_matrix(rows, baseline_tests, baseline_failures)
    # The loop leaves the last scenario loaded. Put the clean book back.
    generate("baseline")
    build("baseline")


def main():
    parser = argparse.ArgumentParser(description="Recon harness task runner")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("generate", "build", "parallel"):
        sub.add_parser(name).add_argument("--scenario", required=True)
    for name in ("summary", "demo", "clean"):
        sub.add_parser(name)
    sub.add_parser("matrix").add_argument("--only", default="")
    sub.add_parser("dbt").add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.command == "clean":
        dbt(["clean"])  # local target/ and dbt_packages/ only; Snowflake schemas stay
    elif args.command == "dbt":
        dbt(args.args)
    elif args.command == "matrix":
        matrix(args.only)
    elif args.command in ("summary", "demo"):
        {"summary": summary, "demo": demo}[args.command]()
    else:
        {"generate": generate, "build": build, "parallel": parallel}[args.command](args.scenario)


if __name__ == "__main__":
    main()

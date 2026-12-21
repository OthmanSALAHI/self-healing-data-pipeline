import os
import subprocess
import sys
from pathlib import Path

from break_pipeline import FAILURES, TEST_DB, docker, reset, run_dbt

ROOT = Path(__file__).parent

MAX_ATTEMPTS = 3

MEASURES = {"temperature_2m", "precipitation", "et0_fao_evapotranspiration", "wind_speed_10m"}
COLUMNS = MEASURES | {"city", "time", "loaded_at"}

def psql(sql):
    return docker("psql", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", TEST_DB, "-Atc", sql).strip()

def current_columns():
    lines = psql(
        "SELECT column_name || ':' || data_type FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = 'raw_weather'"
    )
    return dict(line.split(":") for line in lines.splitlines())

def rename_back():
    actual = set(current_columns())
    missing = COLUMNS - actual
    unknown = actual - COLUMNS
    if len(missing) != 1 or len(unknown) != 1:
        return None
    old, new = unknown.pop(), missing.pop()
    psql(f'ALTER TABLE raw_weather RENAME COLUMN "{old}" TO "{new}"')
    return f"renamed {old} to {new}"

def fix_types():
    wrong = [c for c, t in current_columns().items() if c in MEASURES and t != "double precision"]
    if not wrong:
        return None

    psql("DROP VIEW IF EXISTS analytics.stg_weather CASCADE")
    for column in wrong:
        psql(f"ALTER TABLE raw_weather ALTER COLUMN {column} TYPE double precision USING {column}::double precision")
    return f"changed {wrong} back to numbers"

def fetch_again():
    # DB_NAME sends ingest.py to the copy instead of the real database
    subprocess.run(
        [sys.executable, "ingest.py"], cwd=ROOT, env={**os.environ, "DB_NAME": TEST_DB},
        check=True, capture_output=True,
    )
    return "fetched the data again from the API"

def apply_rule(problems):
    """Apply one rule and return what was done, or None if no rule fits."""
    messages = " ".join(message for _, message in problems.values())
    if "operator does not exist: text" in messages:
        return fix_types()
    if 'column "' in messages and "does not exist" in messages:
        return rename_back()
    if all(status == "fail" for status, _ in problems.values()):
        return fetch_again()
    return None

def repair():
    """Repair the copy. Return (is it healthy?, list of actions)."""
    actions = []
    for _ in range(MAX_ATTEMPTS):
        problems = run_dbt()
        if not problems:
            return True, actions
        action = apply_rule(problems)
        if action is None:
            return False, actions + ["no rule for this problem"]
        actions.append(action)
    return not run_dbt(), actions


if __name__ == "__main__":
    not_repaired = []
    for name, (sql, _, _) in FAILURES.items():
        reset()
        psql("CREATE TABLE original AS SELECT * FROM raw_weather")
        psql(sql)
        healthy, actions = repair()
        print(f"{'REPAIRED' if healthy else 'FAILED  '} {name}: {actions or 'nothing to do'}")
        if healthy:
            # green tests don't prove the values are right, so compare with the original
            different = psql("""
                SELECT count(*) FROM original o LEFT JOIN raw_weather r USING (city, time)
                WHERE (o.temperature_2m, o.precipitation, o.et0_fao_evapotranspiration, o.wind_speed_10m)
                IS DISTINCT FROM
                (r.temperature_2m, r.precipitation, r.et0_fao_evapotranspiration, r.wind_speed_10m)
            """)
            print(f"         rows different from the original: {different}")
        else:
            not_repaired.append(name)
    reset()
    if not_repaired:
        raise SystemExit(f"Not repaired: {not_repaired}")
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
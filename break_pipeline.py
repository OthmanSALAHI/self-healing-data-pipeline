import json
import subprocess
from pathlib import Path

DBT_DIR = Path(__file__).parent / "weather_dbt"
RESULTS = DBT_DIR / "target" / "run_results.json"
TEST_DB = "weather_test"  # never put the real database here

# name: (SQL that breaks the copy, dbt node that should catch it, expected status)
FAILURES = {
    "healthy": ("SELECT 1", None, None),
    "negative_rain": (
        "UPDATE raw_weather SET precipitation = -5 WHERE city = 'Zagoura'",
        "no_negative_rain", "fail",
    ),
    "null_temperature": (
        "UPDATE raw_weather SET temperature_2m = NULL WHERE city = 'Rabat'",
        "not_null_stg_weather_temperature_c", "fail",
    ),
    "renamed_column": (
        "ALTER TABLE raw_weather RENAME COLUMN temperature_2m TO temp_2m",
        "stg_weather", "error",
    ),
    "wrong_type": (
        "DROP VIEW analytics.stg_weather CASCADE; "
        "ALTER TABLE raw_weather ALTER COLUMN precipitation TYPE text",
        "no_negative_rain", "error",
    ),
    "missing_hours": (
        "DELETE FROM raw_weather WHERE city = 'Agadir' AND extract(hour FROM time) < 6",
        "full_days", "fail",
    ),
}


def docker(*command):
    return subprocess.run(["docker", "exec", "weather-db", *command], check=True, capture_output=True, text=True).stdout

def reset():
    docker("dropdb", "-U", "postgres", "--force", "--if-exists", TEST_DB)
    docker("createdb", "-U", "postgres", TEST_DB)
    docker("sh", "-c", f"pg_dump -U postgres weather | psql -q -v ON_ERROR_STOP=1 -U postgres {TEST_DB}")


def run_dbt():
    RESULTS.unlink(missing_ok=True)  # never read the results of an older run
    subprocess.run(["dbt", "build", "--target", "test"], cwd=DBT_DIR, capture_output=True)
    results = json.loads(RESULTS.read_text(encoding="utf-8"))["results"]
    # keep only the problems: {node name: (status, message)}
    return {
        r["unique_id"].split(".")[2]: (r["status"], r["message"])
        for r in results
        if r["status"] in ("fail", "error")
    }


wrong = []

if __name__ == "__main__":
    for name, (sql, node, status) in FAILURES.items():
        reset()
        docker("psql", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", TEST_DB, "-c", sql)
        problems = run_dbt()

        found = {n: s for n, (s, _) in problems.items()}
        expected = {node: status} if node else {}
        ok = found == expected
        print(f"{'OK   ' if ok else 'WRONG'} {name}: {problems or 'no problem found'}")
        if not ok:
            wrong.append(name)

    reset()
    if wrong:
        raise SystemExit(f"Not detected as expected: {wrong}")
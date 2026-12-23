import json
import subprocess

from break_pipeline import TEST_DB, docker
from repair import current_columns, psql


def look_at_table():
    """Return the columns, their types and 5 sample rows of raw_weather, as text for the LLM."""
    # only 5 rows, to stay under Groq's tokens per minute limit
    rows = psql("SELECT json_agg(r) FROM (SELECT * FROM raw_weather ORDER BY random() LIMIT 5) r")
    return json.dumps({"columns": current_columns(), "sample_rows": json.loads(rows or "[]")})


def run_sql(sql):
    """Run the LLM's SQL on the copy and return the result or the error, as text for the LLM."""
    if sql.strip().startswith("\\"):
        return "ERROR: only SQL is allowed"  # psql commands like \! can open a shell
    # the LLM never works as postgres: this user can only change raw_weather and dbt's views in the copy
    psql("""
        DO $$ BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agent') THEN CREATE ROLE agent LOGIN; END IF;
        END $$;
        ALTER ROLE agent SET statement_timeout = '30s';
        ALTER TABLE IF EXISTS raw_weather OWNER TO agent;
        ALTER SCHEMA analytics OWNER TO agent;
    """)
    try:
        output = docker("psql", "-v", "ON_ERROR_STOP=1", "-U", "agent", "-d", TEST_DB, "-c", sql)
    except subprocess.CalledProcessError as e:
        output = e.stderr
    return output[:1000]  # short answers, to stay under Groq's limit


if __name__ == "__main__":
    print(look_at_table())

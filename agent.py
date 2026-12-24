import json
import os
import subprocess

from dotenv import load_dotenv
from openai import OpenAI

from break_pipeline import TEST_DB, docker, reset, run_dbt
from repair import current_columns, fetch_again, psql

load_dotenv()
# max_retries: the library waits and tries again when Groq's limit is reached
client = OpenAI(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ["LLM_API_KEY"], max_retries=5)

MAX_STEPS = 10

INSTRUCTIONS = """You repair a broken data pipeline. The PostgreSQL table raw_weather has one row per city and hour:
city text, time timestamptz, temperature_2m (Celsius), precipitation (mm), et0_fao_evapotranspiration (mm),
wind_speed_10m (km/h), loaded_at timestamptz. The 4 measurements are double precision.
dbt reads this table and tests it. Find the cause of the dbt problems and repair raw_weather.
Look at the data before you change it. Never delete rows and never invent values.
A column used by a view can't change its type: drop the view analytics.stg_weather with CASCADE first, dbt creates it again.
When the repair is finished, answer without calling a tool."""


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


TOOLS = {"look_at_table": look_at_table, "run_sql": run_sql, "fetch_again": fetch_again}


def ask_llm(messages):
    """Send the conversation to the LLM and return its answer: a tool to call, or text."""
    no_arguments = {"type": "object", "properties": {}}
    sql_argument = {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}
    tools = [
        ("look_at_table", "See the columns, their types and 5 random rows of raw_weather", no_arguments),
        ("run_sql", "Run PostgreSQL SQL on the database and get the result or the error", sql_argument),
        ("fetch_again", "Fetch the past 7 days and the forecast from the API again, to replace bad or missing rows. "
                        "It needs the correct column names", no_arguments),
    ]
    response = client.chat.completions.create(
        model=os.environ["LLM_MODEL"],
        messages=messages,
        tools=[
            {"type": "function", "function": {"name": name, "description": description, "parameters": parameters}}
            for name, description, parameters in tools
        ],
    )
    return response.choices[0].message


def call_tool(call):
    """Run the tool that the LLM asked for and return the result or the error, as text for the LLM."""
    try:
        arguments = json.loads(call.function.arguments or "{}") or {}
        return TOOLS[call.function.name](**arguments)
    except subprocess.CalledProcessError as e:
        return f"ERROR: {str(e.stderr)[-500:]}"
    except (KeyError, TypeError, ValueError) as e:
        return f"ERROR: wrong tool or arguments: {e}"


def agent_repair():
    """Let the LLM repair the copy. Return (is it healthy?, list of actions), like repair()."""
    problems = run_dbt()
    if not problems:
        return True, []
    actions = []
    messages = [
        {"role": "system", "content": INSTRUCTIONS},
        {"role": "user", "content": f"dbt problems: {json.dumps(problems)}"},
    ]
    for _ in range(MAX_STEPS):
        answer = ask_llm(messages)
        if answer.tool_calls:
            messages.append({
                "role": "assistant",
                "content": answer.content,
                "tool_calls": [call.model_dump() for call in answer.tool_calls],
            })
            for call in answer.tool_calls:
                actions.append(f"{call.function.name} {call.function.arguments}")
                messages.append({"role": "tool", "tool_call_id": call.id, "content": call_tool(call)})
            continue
        # the LLM says it is finished, but only dbt decides
        problems = run_dbt()
        if not problems:
            return True, actions
        messages.append({"role": "assistant", "content": answer.content or ""})
        messages.append({"role": "user", "content": f"Not repaired yet. dbt problems: {json.dumps(problems)}"})
    return not run_dbt(), actions


if __name__ == "__main__":
    # the failure that the fixed rules can't repair
    reset()
    psql("ALTER TABLE raw_weather RENAME COLUMN temperature_2m TO a; ALTER TABLE raw_weather RENAME COLUMN precipitation TO b")
    healthy, actions = agent_repair()
    print("REPAIRED" if healthy else "FAILED", *actions, sep="\n")

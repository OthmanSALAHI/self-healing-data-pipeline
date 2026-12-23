import json

from repair import current_columns, psql


def look_at_table():
    """Return the columns, their types and 5 sample rows of raw_weather, as text for the LLM."""
    # only 5 rows, to stay under Groq's tokens per minute limit
    rows = psql("SELECT json_agg(r) FROM (SELECT * FROM raw_weather ORDER BY random() LIMIT 5) r")
    return json.dumps({"columns": current_columns(), "sample_rows": json.loads(rows or "[]")})


if __name__ == "__main__":
    print(look_at_table())

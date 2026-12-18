from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

BIN = "/opt/airflow/pipeline/bin"

with DAG(
    "weather_pipeline",
    start_date=datetime(2026, 12, 1),
    schedule="0 6 * * *",  # every day at 06:00 UTC
    catchup=False,  # don't run the missed past days
):
    ingest = BashOperator(
        task_id="ingest",
        bash_command=f"cd /opt/project && {BIN}/python ingest.py",
        retries=2,
        retry_delay=timedelta(minutes=1),
    )
    transform = BashOperator(
        task_id="dbt_build",
        bash_command=f"cd /opt/project/weather_dbt && {BIN}/dbt build",
    )
    ingest >> transform
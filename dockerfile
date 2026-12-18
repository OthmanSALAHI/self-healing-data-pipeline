FROM apache/airflow:3.1.0
COPY requirements.txt /tmp/requirements.txt
RUN python -m venv /opt/airflow/pipeline && /opt/airflow/pipeline/bin/pip install -r /tmp/requirements.txt
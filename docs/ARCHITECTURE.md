# Architecture

A data pipeline that monitors weather risk for agriculture in 10 Moroccan cities, and that aims to detect and repair its own failures.

## Overview

```mermaid
flowchart LR
    API[Open-Meteo API] --> ING[ingest.py]

    subgraph AF[Airflow: every day at 06:00 UTC]
        ING --> DBT[dbt build]
    end

    subgraph PG[PostgreSQL: weather]
        RAW[(raw_weather)] --> STG[stg_weather]
        STG --> T{dbt tests}
        T -->|pass| DAILY[daily_weather]
        T -->|fail| STOP[daily_weather is not rebuilt]
    end

    ING --> RAW
    DBT -.runs.-> STG
```

## Components

| Component | Role | Files |
|---|---|---|
| Open-Meteo | Source of hourly forecasts | - |
| Ingestion | Fetches 10 cities and loads them into PostgreSQL | `ingest.py` |
| PostgreSQL 16 | Stores raw and transformed data | container `weather-db`, volume `weather-data` |
| dbt | Transforms and tests the data | `weather_dbt/` |
| Airflow 3.1 | Schedules the tasks and retries ingestion | `dags/`, `airflow/`, `dockerfile`, `docker-compose.yml` |
| Failure injection | Breaks a copy of the database on purpose | `break_pipeline.py` |
| Rule-based repair | Repairs the copy with fixed rules | `repair.py` |
| LLM agent | Investigates and repairs failures | planned |

## Data layers

| Layer | Object | Type | Content |
|---|---|---|---|
| Raw | `public.raw_weather` | table | One row per city and hour, as received |
| Staging | `analytics.stg_weather` | view | Same rows, with clear names and units |
| Mart | `analytics.daily_weather` | view | One row per city and day |

`raw_weather` columns:

| Column | Type | Unit |
|---|---|---|
| `city` | `TEXT` | - |
| `time` | `TIMESTAMPTZ` | UTC |
| `temperature_2m` | `DOUBLE PRECISION` | °C |
| `precipitation` | `DOUBLE PRECISION` | mm |
| `et0_fao_evapotranspiration` | `DOUBLE PRECISION` | mm |
| `wind_speed_10m` | `DOUBLE PRECISION` | km/h |
| `loaded_at` | `TIMESTAMPTZ` | UTC |

Main indicator: `water_deficit_mm = ET0 - rain`. The higher it is, the more irrigation is needed.

## Daily run

1. Airflow starts `ingest.py`. If it fails, it tries again up to 2 times, 1 minute apart.
2. `ingest.py` fetches the past 7 days and the 7-day forecast for each city.
3. Rows are inserted, or updated if the same city and hour already exist.
4. If a city failed, the other cities are still saved, but the task fails and dbt does not run.
5. Otherwise `dbt build` creates `stg_weather`, tests it, then creates `daily_weather`.
6. If a test fails, dbt skips `daily_weather` and the task turns red.

## Data quality

| Test | Detects |
|---|---|
| `not_null` on the 4 measurements | Missing values |
| `no_negative_rain` | Impossible rain |
| `full_days` | Days that do not have 24 hours |

- **FAIL**: the test ran and found bad data.
- **ERROR**: the SQL could not run, often because the table structure changed.

## Self-healing

Failures are created and repaired in `weather_test`, a copy of the database. The real database `weather` is only read, to make the copy.

```mermaid
flowchart TD
    COPY[Copy weather to weather_test] --> BREAK[Create a failure]
    BREAK --> CHECK[dbt build]
    CHECK --> Q{Problem found?}
    Q -->|no| CMP[Compare values with the original]
    Q -->|yes| RULE{Does a rule fit?}
    RULE -->|yes, up to 3 repairs| FIX[Apply the rule]
    FIX --> CHECK
    RULE -->|no| GIVEUP[Not repaired]
```

| Failure | Detected by | Rule |
|---|---|---|
| Negative rain | `no_negative_rain` FAIL | Fetch the data again |
| Null temperature | `not_null` FAIL | Fetch the data again |
| Missing hours | `full_days` FAIL | Fetch the data again |
| Renamed column | `stg_weather` ERROR | Rename the column back |
| Wrong column type | `no_negative_rain` ERROR | Change the column back to a number |

Green tests do not prove that the values are right, so each repaired table is also compared with the original.

### Planned: LLM agent

The agent will replace the "Does a rule fit?" step. It will inspect the error, the columns and sample values, propose a fix, and try it on the copy. The rules are the baseline it will be compared with, on success rate, recovery time and cost.

## Design decisions

| Decision | Reason |
|---|---|
| Upsert on `(city, time)` | Running the pipeline twice never creates duplicates |
| Fetch the past 7 days | Fills gaps and makes past days repairable |
| Views instead of tables in dbt | The data is small, and views are always up to date |
| Separate venv for the pipeline in the Airflow image | Avoids conflicts with Airflow's own packages |
| Failures only in `weather_test` | The real data stays safe |
| Passwords in `.env` | Keeps them out of the code, and Git ignores the file |

## Limits

- The values are weather model estimates, not measurements made on farms.
- ET0 is calculated for reference grass. Real crops need a correction factor (Kc).
- Only the latest forecast for each hour is kept.
- Fetching again cannot repair data older than 7 days.
- The rules cannot repair two renamed columns, because they cannot tell which is which.
- Repair runs by hand on the copy. It is not connected to Airflow or to the real database yet.
- Airflow runs in standalone mode on one PC, which is for development only.

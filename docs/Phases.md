## this docs is the phases of this project
### Phase 1
- fetching the data from API and store it in PostgresSQL
```
docker run --name weather-db -e POSTGRES_PASSWORD=devpass -e POSTGRES_DB=weather -p 5432:5432 -v weather-data:/var/lib/postgresql/data -d postgres:16
```
- after than we create the file ingest.py, that ingest the data from the source "API"

```
python ingest.py
```
- in ingest.py there is the part where i get the data from the API, then create a table `raw_weather` that has 7 columns, 'city, time, temperature, precs, et0, wind_speed, loaded_at', and load the data on it in postgres

-fixing some bugs because i am a little bad developer because of AI :)

### Phase 2
- the problem here is when i run ingest.py many times, the data is duplicated, i had 21840 rows but only 1680 are unique
- so we add `UNIQUE (city, time)` in the table, and `ON CONFLICT DO UPDATE` in the insert, that means if the row already exists it just updates it, not adding it again
- the time is now `TIMESTAMPTZ` in UTC, because before it the timezone was not clear
- if a city failed to request, the script continues with the others, then it stops with an error at the end, so we know there is a problem
- to see how many rows
```
docker exec weather-db psql -U postgres -d weather -c "SELECT count(*) FROM raw_weather;"
```

### Phase 3
- using dbt to transform the data from raw to something useful for the farmers
- `stg_weather` is the same data but with clear names
- `daily_weather` makes the hours as days, one row for each city and day, and it has the `water_deficit_mm` = et0 - rain, if it's high that means the crops need more water
- then the tests, `no_negative_rain` because the rain can't be negative, and `full_days` because each day should have 24 hours
```
cd weather_dbt
dbt build
```
- if a test failed, dbt skips `daily_weather`, so the bad data doesn't go to the farmers

### Phase 4
- now Airflow runs all of this every day at 06:00 UTC, instead of me
- Airflow doesn't work on windows directly, so we use docker, with the `dockerfile` and `docker-compose.yml`
- the DAG is in `dags/weather_pipeline.py`, it has 2 tasks, `ingest` then `dbt_build`
- the port 8080 was already used in my pc, so i changed it to 8081
```
docker compose up --build -d
```
- then open `http://localhost:8081` and trigger the pipeline, the green color is the best color :)

### Phase 5
- here we break the pipeline, yes by purpose, to see if the tests can detect the problem
- we don't break the real data, we work on a copy of the database, its name is `weather_test`
- the failures that we create:
  - negative rain
  - null temperature
  - renamed column
  - wrong type, the rain becomes a text
  - missing hours
- the null temperature was not detected at first, dbt was green but the data was bad, so we add the `not_null` tests in `schema.yml`
- what i learned: green doesn't mean the data is correct, it means only that the tests passed
```
python break_pipeline.py
```

### Phase 6
- detecting the problem is good, but now we repair it with fixed rules in `repair.py`, no AI agent yet
- it reads the error of dbt, applies a rule, then runs dbt again, 3 times maximum
- the rules:
  - renamed column -> rename it back
  - wrong type -> change it back to number
  - null, negative rain or missing hours -> fetch the data again from the API
- we add `past_days: 7` in ingest.py, because without it the API gives only the data from today, so the past days can't be repaired
- after the repair we compare the data with the original, because of what i learned in phase 5
```
python ingest.py
python repair.py
```
- the limit: if 2 columns are renamed, the rules can't know which one is which, so it gives up

### Phase 7 (next)
- the AI agent, it will look at the error and the data, then try to repair the problem on the copy
- after that we compare it with the rules of phase 6, to see which one is better

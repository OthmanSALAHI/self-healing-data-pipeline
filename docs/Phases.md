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

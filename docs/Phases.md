## this docs is the phases of this project
### Phase 1
- fetching the data from API and store it in PostgresSQL
```
docker run --name weather-db -e POSTGRES_PASSWORD=devpass -e POSTGRES_DB=weather -p 5432:5432 -v weather-data:/var/lib/postgresql/data -d postgres:16
```
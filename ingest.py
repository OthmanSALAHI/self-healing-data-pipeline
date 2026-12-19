import requests
import psycopg
from datetime import datetime, timezone
import os
from dotenv import load_dotenv


load_dotenv()
DB_HOST = os.environ["DB_HOST"]
DB_USER = os.environ["DB_USER"]
DB_PORT = os.environ["DB_PORT"]
DB_NAME = os.environ["DB_NAME"]
DB_PASSWORD = os.environ["DB_PASSWORD"]


URL = "https://api.open-meteo.com/v1/forecast"
TABLE = "raw_weather"

cities = [
    {"name": "Casablanca", "latitude": 33.57, "longitude": -7.59},
    {"name": "Rabat", "latitude": 34.02, "longitude": -6.84},
    {"name": "Kenitra", "latitude": 34.26, "longitude": -6.58},
    {"name": "Marrakesh", "latitude": 31.63, "longitude": -7.99},
    {"name": "Agadir", "latitude": 30.43, "longitude": -9.60},
    {"name": "Biougra", "latitude": 30.21, "longitude": -9.37},
    {"name": "Dakhla", "latitude": 23.68, "longitude": -15.96},
    {"name": "Laayoune", "latitude": 27.15, "longitude": -13.20},
    {"name": "Zagoura", "latitude": 30.33, "longitude": -5.84},
    {"name": "Oujda", "latitude": 34.68, "longitude": -1.91},
]

def fetch_weather(city):
    params = {
        "latitude": city["latitude"],
        "longitude": city["longitude"],
        "hourly": "temperature_2m,precipitation,et0_fao_evapotranspiration,wind_speed_10m",
        "past_days": 7,
    }
    
    response = requests.get(URL, params=params, timeout=10)
    response.raise_for_status()
    return response.json()

    
rows = []
failed_cities = []
for city in cities:
    try:
        data = fetch_weather(city)
    except requests.RequestException as e:
        print(f" the city {city} is failed to request !")
        failed_cities.append(city["name"])
        continue
    times = data["hourly"]["time"]
    temperatures = data["hourly"]["temperature_2m"]
    precs = data["hourly"]["precipitation"]
    et0s = data["hourly"]["et0_fao_evapotranspiration"]
    winds = data["hourly"]["wind_speed_10m"]
    
    for time, temp, prec, et0, wind in zip(times, temperatures, precs, et0s, winds):
        utc_time = datetime.fromisoformat(time).replace(tzinfo=timezone.utc)
        rows.append((city["name"], utc_time, temp, prec, et0, wind))

with psycopg.connect(host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASSWORD) as conn:
    conn.execute(f"""CREATE TABLE IF NOT EXISTS {TABLE} (
        city TEXT NOT NULL,
        time TIMESTAMPTZ NOT NULL,
        temperature_2m DOUBLE PRECISION,
        precipitation DOUBLE PRECISION,
        et0_fao_evapotranspiration DOUBLE PRECISION,
        wind_speed_10m DOUBLE PRECISION,
        loaded_at TIMESTAMPTZ DEFAULT now(),
        UNIQUE (city, time)
        
    )""")
    
    with conn.cursor() as cur:
        cur.executemany(
            f"""INSERT INTO {TABLE} 
            (city, time, temperature_2m, precipitation, et0_fao_evapotranspiration, wind_speed_10m) 
            VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (city, time) DO UPDATE SET
            temperature_2m = EXCLUDED.temperature_2m,
            precipitation = EXCLUDED.precipitation,
            et0_fao_evapotranspiration = EXCLUDED.et0_fao_evapotranspiration,
            wind_speed_10m = EXCLUDED.wind_speed_10m,
            loaded_at = now()""",
            rows,
        )
    
        count = conn.execute(f"SELECT DISTINCT city FROM {TABLE};").fetchall()
        if count:
            print("the data is ingested successfully !")
        else:
            print("database is empty !")
if failed_cities:
    raise SystemExit(f"Failed cities: {failed_cities}")
import requests

URL = "https://api.open-meteo.com/v1/forecast"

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
    }
    
    response = requests.get(URL, params=params, timeout=10)
    response.raise_for_status()
    return response.json()

for city in cities:
    try:
        data = fetch_weather(city)
    except requests.RequestException as e:
        print(f" the city {city} is failed to request !")
        continue
    times = data["hourly"]["time"]
    temperatures = data["hourly"]["temperature_2m"]
    evapos = data["hourly"]["et0_fao_evapotranspiration"]
    precips = data["hourly"]["precipitation"]
    
    for time, temperature, evapo, precip  in zip(times, temperatures, evapos, precips):
        print(f"{city["name"]}, {time}, {temperature}, {evapo}, {precip}")
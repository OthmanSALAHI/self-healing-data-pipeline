select city,
    (forecast_time at time zone 'UTC')::date as day,
    min(temperature_c) as min_temp_c,
    max(temperature_c) as max_temp_c,
    sum(rain_mm) as rain_mm,
    sum(et0_mm) as et0_mm,
    max(wind_kmh) as max_wind_kmh,
    sum(et0_mm) - sum(rain_mm) as water_deficit_mm
from {{ ref('stg_weather') }}
group by 1, 2
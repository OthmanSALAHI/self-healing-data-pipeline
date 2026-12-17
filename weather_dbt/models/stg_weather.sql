select city,
    time as forecast_time,
    temperature_2m as temperature_c,
    precipitation as rain_mm,
    et0_fao_evapotranspiration as et0_mm,
    wind_speed_10m as wind_kmh
from {{source('raw', 'raw_weather')}}
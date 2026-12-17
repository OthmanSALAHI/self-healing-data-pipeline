select city, (forecast_time at time zone 'UTC')::date as day, count(*)
from {{ ref('stg_weather') }}
group by 1, 2
having count(*) <> 24
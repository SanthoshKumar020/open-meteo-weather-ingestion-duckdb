-- Daily rollup per city: the first question anyone asks of hourly data.
SELECT
    city,
    CAST(observed_at AS DATE)        AS day,
    COUNT(*)                          AS hours,
    ROUND(MIN(temperature_c), 1)      AS min_temp_c,
    ROUND(MAX(temperature_c), 1)      AS max_temp_c,
    ROUND(AVG(temperature_c), 1)      AS avg_temp_c,
    ROUND(SUM(precipitation_mm), 1)   AS total_precip_mm,
    ROUND(MAX(wind_speed_kmh), 1)     AS max_wind_kmh
FROM weather_hourly
GROUP BY city, day
ORDER BY city, day;

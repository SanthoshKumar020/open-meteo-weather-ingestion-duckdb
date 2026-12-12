-- Each check returns one row; a healthy load has failures = 0 everywhere.
SELECT 'duplicate_city_hour' AS check_name, COUNT(*) AS failures
FROM (
    SELECT city, observed_at
    FROM weather_hourly
    GROUP BY city, observed_at
    HAVING COUNT(*) > 1
)
UNION ALL
SELECT 'null_temperature', COUNT(*)
FROM weather_hourly WHERE temperature_c IS NULL
UNION ALL
SELECT 'humidity_out_of_range', COUNT(*)
FROM weather_hourly WHERE humidity_pct < 0 OR humidity_pct > 100
UNION ALL
SELECT 'negative_precipitation', COUNT(*)
FROM weather_hourly WHERE precipitation_mm < 0;

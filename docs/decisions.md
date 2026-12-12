# Decisions and limitations

Personal / portfolio project — Week 1 of building in public as a junior
data engineer. Not production experience.

## Decisions

- **Land raw JSON before transforming.** The API response is written to
  `data/raw/<city>/<timestamp>.json` and never overwritten, so a bad
  transform can be replayed from raw instead of re-calling the API.
- **DuckDB, not a server database.** One file, SQL-first, Parquet export
  built in. Right-sized for hourly data from two cities; the SQL ports
  to Postgres/Snowflake with small changes.
- **Upsert on `(city, observed_at)`.** The primary key makes re-runs
  idempotent: loading the same hour twice replaces, never duplicates.
  This is the property that lets a scheduler retry safely.
- **Retry only transient failures.** HTTP 429/5xx and connection errors
  retry with exponential backoff; a 400 fails immediately because it
  means the request itself is wrong.
- **Schema drift: fail on missing, log on extra.** A missing required
  field stops the load loudly. An unexpected new field is logged and
  ignored — it is still preserved in the raw landing.
- **Quality checks in SQL** (`sql/quality_checks.sql`): duplicates,
  null temperatures, humidity range, negative precipitation. The
  pipeline raises if any check fails.

## Limitations

- Two cities, hourly grain, 7-day window — deliberately small.
- Timestamps are stored as local `Asia/Kolkata` wall-clock times from the
  API response, without a timezone column. Fine for one timezone; a
  multi-region version should store UTC plus the source timezone.
- No scheduler yet (that is a later week: Airflow). Run it manually or
  from cron.
- Weather values are whatever Open-Meteo returns (model/reanalysis
  data); this project does not validate them against ground stations.

## One bug I hit and fixed

The first version wrote the raw JSON directly to its final filename. A
crash mid-write would leave a truncated file that looked like a valid
landing. Fixed by writing to a `.tmp` name and renaming atomically, so
a raw file either exists complete or not at all.

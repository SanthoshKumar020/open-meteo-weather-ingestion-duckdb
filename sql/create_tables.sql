-- Personal / portfolio project: hourly weather landed from Open-Meteo.
-- Primary key (city, observed_at) is what makes re-runs idempotent:
-- loading the same hour twice replaces the row instead of duplicating it.
CREATE TABLE IF NOT EXISTS weather_hourly (
    city             VARCHAR NOT NULL,
    latitude         DOUBLE,
    longitude        DOUBLE,
    observed_at      TIMESTAMP NOT NULL,
    temperature_c    DOUBLE,
    humidity_pct     DOUBLE,
    precipitation_mm DOUBLE,
    wind_speed_kmh   DOUBLE,
    source           VARCHAR NOT NULL DEFAULT 'open-meteo',
    ingested_at      TIMESTAMP NOT NULL,
    PRIMARY KEY (city, observed_at)
);

-- One row per pipeline run, so row counts are auditable after the fact.
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id       VARCHAR NOT NULL,
    started_at   TIMESTAMP NOT NULL,
    finished_at  TIMESTAMP,
    cities       VARCHAR,
    rows_loaded  INTEGER,
    rows_in_table INTEGER,
    status       VARCHAR NOT NULL
);

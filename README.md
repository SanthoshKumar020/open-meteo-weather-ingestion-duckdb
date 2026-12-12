# Open-Meteo Weather Ingestion → DuckDB

**Personal / portfolio project** — Week 1 of building in public as a junior
data engineer. Not production experience.

Ingests 7 days of hourly weather for Chennai and Bengaluru from the free
[Open-Meteo](https://open-meteo.com/) API (no API key), lands the raw JSON
immutably, validates the schema, upserts into DuckDB, runs SQL quality
checks, and exports Parquet.

## Why

API ingestion is where pipelines meet reality: transient HTTP failures,
schema drift, and re-runs that must not duplicate data. This project
handles each one explicitly, at a scale small enough to read end to end.

## Architecture

```mermaid
flowchart LR
    A[Open-Meteo API<br/>free, no key] -->|requests + retries<br/>429/5xx backoff| B[Raw JSON landing<br/>data/raw/city/timestamp.json<br/>never overwritten]
    B --> C[Parse + schema validation<br/>missing field = fail<br/>extra field = log & ignore]
    C --> D[(DuckDB<br/>weather_hourly<br/>PK city + observed_at)]
    D --> E[SQL quality checks<br/>duplicates / nulls / ranges]
    D --> F[Parquet export<br/>data/processed/]
    D --> G[pipeline_runs<br/>row-count log]
```

## How to run

```bash
git clone https://github.com/SanthoshKumar020/open-meteo-weather-ingestion-duckdb.git
cd open-meteo-weather-ingestion-duckdb
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m src.pipeline            # live: 7 days incl. today, both cities
python -m src.pipeline --sample   # offline: bundled synthetic sample
python -m src.pipeline --past-days 13   # 14 days incl. today
```

Cities live in `config/cities.json` — add a city by adding one entry.
No secrets are needed; see `.env.example` for the optional API URL override.

Run the tests and linter (same as CI):

```bash
pip install -r requirements-dev.txt
ruff check src tests
pytest -q
```

## Output (measured, 12 Dec 2026 run, local DuckDB)

- Live run: **336 rows loaded** (168 hourly rows × 2 cities,
  6–12 Dec 2026, `Asia/Kolkata`), ~11 seconds including API calls.
- **Re-run check:** running the pipeline again loaded 336 rows and the
  table still held **336 rows — zero duplicates** (upsert on
  `city + observed_at`).
- Quality checks (`sql/quality_checks.sql`): duplicate city-hour,
  null temperature, humidity out of range, negative precipitation —
  **0 failures on all four**.
- Parquet export: `data/processed/weather_hourly.parquet` (~6 KB for
  336 rows).
- Daily rollup (`sql/daily_summary.sql`) from that run, excerpt:

  | city | day | hours | min °C | max °C | avg °C | precip mm |
  |---|---|---|---|---|---|---|
  | Bengaluru | 2026-12-12 | 24 | 16.1 | 29.6 | 22.3 | 0.0 |
  | Chennai | 2026-12-12 | 24 | 23.0 | 29.7 | 26.2 | 0.0 |

- Tests: 10 passed (parsing, schema drift, retry behaviour, immutable
  raw landing, idempotent reload, offline end-to-end + re-run).

## Repo layout

```
src/        fetch.py (retries, raw landing) · transform.py (schema) ·
            load.py (DuckDB upsert, checks, Parquet) · pipeline.py (CLI)
sql/        create_tables.sql · daily_summary.sql · quality_checks.sql
tests/      pytest suite (offline, sample data)
config/     cities.json
data/sample/  synthetic Open-Meteo-shaped payloads for offline runs
docs/       decisions.md — why each choice, limitations, one bug fixed
.github/    CI: ruff + pytest + sample smoke run on every PR
```

## Decisions

- **Land raw first, never overwrite.** Any load can be replayed from
  `data/raw/` without re-calling the API; a crash mid-write cannot leave
  a truncated raw file (write-to-temp, then atomic rename).
- **Upsert, not append.** The `(city, observed_at)` primary key is what
  makes scheduler retries safe.
- **Retry only transient failures.** 429/5xx and connection errors retry
  with exponential backoff; a 400 fails immediately — it means the
  request is wrong.
- **Schema drift policy:** missing required field = fail loudly;
  unexpected new field = log and ignore (still preserved in raw).
- **DuckDB over a server database:** one file, SQL-first, Parquet built
  in — right-sized here, and the SQL ports elsewhere.

Full reasoning: [`docs/decisions.md`](docs/decisions.md).

## Limitations

- Two cities, hourly grain, 7-day window — deliberately small.
- Timestamps are `Asia/Kolkata` wall-clock times as returned by the API,
  with no timezone column. A multi-region version should store UTC plus
  source timezone.
- No scheduler yet — run manually or from cron (orchestration is a later
  week's project).
- Values are Open-Meteo model/reanalysis data; not validated against
  ground stations.

## Stack

Python · requests · DuckDB · SQL · Parquet · pytest · ruff · GitHub Actions

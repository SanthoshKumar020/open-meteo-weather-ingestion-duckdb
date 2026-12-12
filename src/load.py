"""Load hourly rows into DuckDB and export Parquet."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

logger = logging.getLogger(__name__)

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"


def connect(db_path: str | Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(db_path))
    con.execute((SQL_DIR / "create_tables.sql").read_text(encoding="utf-8"))
    return con


def load_rows(con: duckdb.DuckDBPyConnection, rows: list[dict[str, Any]]) -> int:
    """Upsert rows on (city, observed_at); re-runs create zero duplicates."""
    if not rows:
        return 0
    ingested_at = datetime.now(UTC).replace(tzinfo=None)
    con.executemany(
        """
        INSERT OR REPLACE INTO weather_hourly (
            city, latitude, longitude, observed_at, temperature_c,
            humidity_pct, precipitation_mm, wind_speed_kmh, source, ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open-meteo', ?)
        """,
        [
            (
                r["city"], r["latitude"], r["longitude"], r["observed_at"],
                r["temperature_c"], r["humidity_pct"], r["precipitation_mm"],
                r["wind_speed_kmh"], ingested_at,
            )
            for r in rows
        ],
    )
    logger.info("loaded rows=%d (upsert on city+observed_at)", len(rows))
    return len(rows)


def row_count(con: duckdb.DuckDBPyConnection) -> int:
    return con.execute("SELECT COUNT(*) FROM weather_hourly").fetchone()[0]


def run_quality_checks(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    sql = (SQL_DIR / "quality_checks.sql").read_text(encoding="utf-8")
    results = {name: failures for name, failures in con.execute(sql).fetchall()}
    for name, failures in results.items():
        logger.info("quality check %s failures=%d", name, failures)
    return results


def export_parquet(con: duckdb.DuckDBPyConnection, parquet_path: Path) -> Path:
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    con.execute(
        "COPY (SELECT * FROM weather_hourly ORDER BY city, observed_at) "
        f"TO '{parquet_path}' (FORMAT PARQUET)"
    )
    logger.info("exported parquet path=%s", parquet_path)
    return parquet_path

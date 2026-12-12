"""End-to-end pipeline: Open-Meteo API -> raw JSON -> DuckDB -> Parquet.

Usage:
    python -m src.pipeline                 # live fetch, 7 days incl. today
    python -m src.pipeline --sample        # offline run on the bundled sample
    python -m src.pipeline --past-days 13  # 14 days incl. today
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from src.fetch import fetch_weather, land_raw
from src.load import connect, export_parquet, load_rows, row_count, run_quality_checks
from src.transform import parse_hourly

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent.parent


def load_cities(config_path: Path) -> list[dict]:
    return json.loads(config_path.read_text(encoding="utf-8"))


def run(
    *,
    past_days: int = 6,
    db_path: Path = ROOT / "data" / "weather.duckdb",
    raw_dir: Path = ROOT / "data" / "raw",
    parquet_path: Path = ROOT / "data" / "processed" / "weather_hourly.parquet",
    config_path: Path = ROOT / "config" / "cities.json",
    sample: bool = False,
) -> dict:
    cities = load_cities(config_path)
    run_id = uuid.uuid4().hex[:12]
    started_at = datetime.now(UTC).replace(tzinfo=None)
    con = connect(db_path)
    total_loaded = 0
    try:
        for city in cities:
            if sample:
                sample_file = (
                    ROOT / "data" / "sample"
                    / f"sample_open_meteo_{city['city'].lower()}.json"
                )
                payload = json.loads(sample_file.read_text(encoding="utf-8"))
                logger.info("sample mode city=%s file=%s", city["city"], sample_file)
            else:
                payload = fetch_weather(city, past_days=past_days)
                land_raw(payload, city["city"], raw_dir)
            rows = parse_hourly(payload, city["city"])
            total_loaded += load_rows(con, rows)

        checks = run_quality_checks(con)
        failed = {k: v for k, v in checks.items() if v}
        if failed:
            raise RuntimeError(f"quality checks failed: {failed}")
        export_parquet(con, parquet_path)
        total_in_table = row_count(con)
        con.execute(
            "INSERT INTO pipeline_runs VALUES (?, ?, ?, ?, ?, ?, 'success')",
            [
                run_id, started_at,
                datetime.now(UTC).replace(tzinfo=None),
                ",".join(c["city"] for c in cities),
                total_loaded, total_in_table,
            ],
        )
        summary = {
            "run_id": run_id,
            "cities": [c["city"] for c in cities],
            "rows_loaded": total_loaded,
            "rows_in_table": total_in_table,
            "quality_checks": checks,
            "db_path": str(db_path),
            "parquet_path": str(parquet_path),
        }
        logger.info("run complete %s", summary)
        return summary
    finally:
        con.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--past-days", type=int, default=6)
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "weather.duckdb")
    parser.add_argument("--sample", action="store_true",
                        help="run offline on data/sample payloads")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    summary = run(past_days=args.past_days, db_path=args.db, sample=args.sample)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

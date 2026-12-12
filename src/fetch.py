"""Fetch hourly weather from the free Open-Meteo API, with retries.

No API key is required. Raw payloads are landed immutably: a raw file is
never overwritten once written, so any load can be replayed and audited.
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.open-meteo.com/v1/forecast"
HOURLY_FIELDS = [
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "wind_speed_10m",
]


def build_params(city: dict[str, Any], past_days: int = 6) -> dict[str, Any]:
    """Build Open-Meteo query params for one city.

    Default ``past_days=6, forecast_days=1`` returns exactly 7 days
    including today (168 hourly rows per city).
    """
    return {
        "latitude": city["latitude"],
        "longitude": city["longitude"],
        "hourly": ",".join(HOURLY_FIELDS),
        "past_days": past_days,
        "forecast_days": 1,
        "timezone": "Asia/Kolkata",
    }


def fetch_weather(
    city: dict[str, Any],
    past_days: int = 6,
    *,
    session: Any | None = None,
    base_url: str | None = None,
    max_attempts: int = 3,
    backoff_seconds: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Fetch one city's payload, retrying transient failures.

    Retries on connection errors and HTTP 429/5xx with exponential
    backoff. Other HTTP errors fail immediately: retrying a 400 only
    hides a bug in the request.
    """
    url = base_url or os.environ.get("OPEN_METEO_BASE_URL", DEFAULT_BASE_URL)
    http = session or requests.Session()
    params = build_params(city, past_days=past_days)
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = http.get(url, params=params, timeout=timeout)
            if response.status_code == 429 or response.status_code >= 500:
                raise requests.HTTPError(
                    f"HTTP {response.status_code}", response=response
                )
            response.raise_for_status()
            payload = response.json()
            logger.info(
                "fetched city=%s attempt=%d status=%d",
                city["city"], attempt, response.status_code,
            )
            return payload
        except (requests.ConnectionError, requests.Timeout) as exc:
            last_error = exc
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status is not None and status != 429 and status < 500:
                raise
            last_error = exc
        if attempt < max_attempts:
            delay = backoff_seconds * (2 ** (attempt - 1))
            logger.warning(
                "fetch failed city=%s attempt=%d/%d error=%s retry_in=%.1fs",
                city["city"], attempt, max_attempts, last_error, delay,
            )
            sleep(delay)

    raise RuntimeError(
        f"Open-Meteo fetch failed for {city['city']} after "
        f"{max_attempts} attempts: {last_error}"
    ) from last_error


def land_raw(payload: dict[str, Any], city: str, raw_dir: Path) -> Path:
    """Write the raw payload immutably; never overwrite an existing file.

    The filename carries the UTC fetch timestamp, so a re-run lands a new
    file instead of mutating history. If the exact path already exists
    (same-second re-run), the existing file is kept and returned.
    """
    fetched_at = datetime.now(UTC)
    city_dir = raw_dir / city.lower().replace(" ", "_")
    city_dir.mkdir(parents=True, exist_ok=True)
    path = city_dir / f"{fetched_at:%Y%m%dT%H%M%SZ}.json"
    if path.exists():
        logger.info("raw file already exists, keeping immutable copy: %s", path)
        return path
    envelope = {
        "city": city,
        "fetched_at_utc": fetched_at.isoformat(),
        "source": "open-meteo",
        "payload": payload,
    }
    # Write to a temp name then rename, so a crash never leaves a
    # half-written raw file that looks complete.
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(envelope), encoding="utf-8")
    tmp.rename(path)
    logger.info("landed raw payload city=%s path=%s", city, path)
    return path

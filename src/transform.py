"""Validate and flatten an Open-Meteo payload into hourly rows.

Schema drift is handled explicitly: missing required fields fail loudly,
unexpected new fields are logged and ignored (the raw file still holds
them, so nothing is lost).
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

REQUIRED_HOURLY_FIELDS = [
    "time",
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "wind_speed_10m",
]


class SchemaDriftError(ValueError):
    """Raised when the API payload no longer matches the expected schema."""


def parse_hourly(payload: dict[str, Any], city: str) -> list[dict[str, Any]]:
    """Flatten the column-oriented hourly block into row dicts."""
    hourly = payload.get("hourly")
    if not isinstance(hourly, dict):
        raise SchemaDriftError("payload has no 'hourly' object")

    missing = [f for f in REQUIRED_HOURLY_FIELDS if f not in hourly]
    if missing:
        raise SchemaDriftError(f"missing required hourly fields: {missing}")

    unexpected = sorted(set(hourly) - set(REQUIRED_HOURLY_FIELDS))
    if unexpected:
        logger.warning(
            "schema drift: ignoring unexpected hourly fields %s "
            "(kept in raw landing)", unexpected,
        )

    lengths = {f: len(hourly[f]) for f in REQUIRED_HOURLY_FIELDS}
    if len(set(lengths.values())) != 1:
        raise SchemaDriftError(f"hourly field lengths differ: {lengths}")

    latitude = payload.get("latitude")
    longitude = payload.get("longitude")
    rows: list[dict[str, Any]] = []
    for i, observed_at in enumerate(hourly["time"]):
        rows.append(
            {
                "city": city,
                "latitude": latitude,
                "longitude": longitude,
                "observed_at": observed_at,
                "temperature_c": hourly["temperature_2m"][i],
                "humidity_pct": hourly["relative_humidity_2m"][i],
                "precipitation_mm": hourly["precipitation"][i],
                "wind_speed_kmh": hourly["wind_speed_10m"][i],
            }
        )
    logger.info("parsed city=%s rows=%d", city, len(rows))
    return rows

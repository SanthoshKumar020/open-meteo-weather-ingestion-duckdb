import json
from pathlib import Path

import pytest
import requests

from src.fetch import fetch_weather, land_raw
from src.load import connect, load_rows, row_count, run_quality_checks
from src.pipeline import run
from src.transform import SchemaDriftError, parse_hourly

ROOT = Path(__file__).resolve().parent.parent


def sample_payload(city="chennai"):
    path = ROOT / "data" / "sample" / f"sample_open_meteo_{city}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_parse_hourly_flattens_columns():
    rows = parse_hourly(sample_payload(), "Chennai")
    assert len(rows) == 48
    assert rows[0]["city"] == "Chennai"
    assert rows[0]["observed_at"] == "2026-12-05T00:00"
    assert rows[0]["temperature_c"] is not None


def test_missing_field_fails_loudly():
    payload = sample_payload()
    del payload["hourly"]["precipitation"]
    with pytest.raises(SchemaDriftError, match="precipitation"):
        parse_hourly(payload, "Chennai")


def test_unexpected_field_is_ignored_not_fatal():
    payload = sample_payload()
    payload["hourly"]["cloud_cover"] = [10] * 48
    assert len(parse_hourly(payload, "Chennai")) == 48


def test_ragged_arrays_fail():
    payload = sample_payload()
    payload["hourly"]["temperature_2m"] = payload["hourly"]["temperature_2m"][:-1]
    with pytest.raises(SchemaDriftError, match="lengths differ"):
        parse_hourly(payload, "Chennai")


def test_reload_is_idempotent_zero_duplicates(tmp_path):
    con = connect(tmp_path / "test.duckdb")
    rows = parse_hourly(sample_payload(), "Chennai")
    load_rows(con, rows)
    first = row_count(con)
    load_rows(con, rows)  # exact re-run
    assert row_count(con) == first == 48
    assert all(v == 0 for v in run_quality_checks(con).values())
    con.close()


def test_raw_landing_never_overwrites(tmp_path):
    first = land_raw({"a": 1}, "Chennai", tmp_path)
    original = first.read_text(encoding="utf-8")
    second = land_raw({"a": 2}, "Chennai", tmp_path)
    if second == first:  # same-second re-run keeps the immutable copy
        assert first.read_text(encoding="utf-8") == original
    else:
        assert json.loads(second.read_text())["payload"] == {"a": 2}
        assert first.read_text(encoding="utf-8") == original


class FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        return self.responses.pop(0)


CITY = {"city": "Chennai", "latitude": 13.0827, "longitude": 80.2707}


def test_fetch_retries_on_500_then_succeeds():
    session = FakeSession([FakeResponse(500), FakeResponse(200, {"ok": True})])
    payload = fetch_weather(CITY, session=session, sleep=lambda _: None)
    assert payload == {"ok": True}
    assert session.calls == 2


def test_fetch_does_not_retry_400():
    session = FakeSession([FakeResponse(400)])
    with pytest.raises(requests.HTTPError):
        fetch_weather(CITY, session=session, sleep=lambda _: None)
    assert session.calls == 1


def test_fetch_gives_up_after_max_attempts():
    session = FakeSession([FakeResponse(503)] * 3)
    with pytest.raises(RuntimeError, match="after 3 attempts"):
        fetch_weather(CITY, session=session, sleep=lambda _: None)


def test_sample_pipeline_end_to_end_and_rerun(tmp_path):
    kwargs = {
        "sample": True,
        "db_path": tmp_path / "weather.duckdb",
        "raw_dir": tmp_path / "raw",
        "parquet_path": tmp_path / "out" / "weather_hourly.parquet",
    }
    first = run(**kwargs)
    assert first["rows_loaded"] == 96  # 48h x 2 cities, synthetic sample
    assert first["rows_in_table"] == 96
    second = run(**kwargs)  # re-run check: zero duplicates
    assert second["rows_in_table"] == 96
    assert Path(kwargs["parquet_path"]).exists()

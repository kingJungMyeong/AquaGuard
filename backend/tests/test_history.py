from datetime import date, datetime

import httpx
import pytest

from app.data.provider import get_snapshot
from app.marine.history import aggregate_day, archived_history, backfill
from app.marine.http import CachedHttp, Reply
from app.marine.providers.common import coordinate, timestamp
from app.marine.service import station_catalog
from app.marine.types import KST

DAY = date(2026, 11, 28)
STAMP = datetime(2026, 11, 29, tzinfo=KST)


def test_daily_mean_excludes_duplicate_invalid_and_wrong_date():
    reply = Reply("ok", [
        {"obsrvndt": "2026-11-28 00:00:00", "wtem": 12},
        {"obsrvndt": "2026-11-28 00:00:00", "wtem": 12},
        {"obsrvndt": "2026-11-28 01:00:00", "wtem": 16},
        {"obsrvndt": "2026-11-28 02:00:00", "wtem": -999},
        {"obsrvndt": "2026-11-27 23:00:00", "wtem": 90},
    ], STAMP)
    avg, count, *_ = aggregate_day(reply, DAY)
    assert (avg, count) == (14, 2)


def test_backfill_persists_and_skips_existing_day(tmp_path):
    path = tmp_path / "archive.sqlite3"
    farm = get_snapshot().farms[0]
    site = next(s for s in station_catalog()["khoa"] if s.code == "DT_0014")
    calls = []
    def handler(request):
        calls.append(request)
        assert request.url.params["reqDate"] == "20261128"
        return httpx.Response(200, json={"response": {"header": {"resultCode": "00"},
            "body": {"items": {"item": [{"obsrvnDt": "2026-11-28 00:00:00", "wtem": 16.4}]}}}})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        http = CachedHttp(client)
        assert backfill(http, "test-key", [site], DAY, DAY, path) == {"saved": 1}
        assert backfill(http, "test-key", [site], DAY, DAY, path) == {}
    assert len(calls) == 1
    reading = archived_history(farm, STAMP, path)[0]
    assert reading.value == 16.4 and reading.station.code == site.code and reading.freshness == "historical"


@pytest.mark.parametrize("target,expected", [
    ("/api/OpenAPI_xml?key=remote", "ok"),
    ("https://example.invalid/api/OpenAPI_xml", "upstream"),
])
def test_nifs_redirect_is_restricted_to_observed_official_target(target, expected):
    seen = []
    def handler(request):
        seen.append(request)
        if len(seen) == 1:
            return httpx.Response(302, headers={"location": target})
        assert request.url.params["key"] == "local-test"
        assert request.url.host == "www.nifs.go.kr"
        return httpx.Response(200, json={"header":{"resultCode":"00"},"items":[{"obs_dat":"20261128"}]})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = CachedHttp(client).get("https://www.nifs.go.kr/OpenAPI_xml", {"id": "cooList"}, "local-test")
    assert result.state == expected
    assert len(seen) == (2 if expected == "ok" else 1)


def test_compact_dates_use_the_expected_precision():
    assert timestamp("20261123") == datetime(2026, 11, 23, tzinfo=KST)
    assert timestamp("202611230630") == datetime(2026, 11, 23, 6, 30, tzinfo=KST)
    assert timestamp("20261123063012") == datetime(2026, 11, 23, 6, 30, 12, tzinfo=KST)

def test_survey_degrees_minutes_seconds_coordinates():
    assert coordinate("129°35´10˝") == pytest.approx(129.586111)
    assert coordinate("34°62´10˝") is None
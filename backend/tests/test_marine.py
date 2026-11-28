from datetime import datetime, timedelta

import httpx
import pytest

from app.data.provider import get_snapshot
from app.main import app
from app.marine.http import CachedHttp, parse_reply
from app.marine.service import MarineService
from app.marine.types import KST
from app.settings import KEY_NAMES, Settings

SECRET = "fixture-secret/+"
NOW = datetime.now(KST).replace(microsecond=0) - timedelta(minutes=10)


def json_reply(*rows):
    return httpx.Response(200, json={"response": {"header": {"resultCode": "00"}, "body": {"items": {"item": rows}}}})


def xml_reply(item):
    return httpx.Response(200, content=f"<response><header><resultCode>00</resultCode></header><body><items><item>{item}</item></items></body></response>".encode())


def mock_response(request):
    params = request.url.params
    assert params.get("serviceKey") == SECRET or params.get("key") == SECRET
    if request.url.path.endswith("/GetDTRecentApiService"):
        assert params["obsCode"].startswith("DT_")
        return json_reply({"obsrvnDt": NOW.isoformat(), "bscTdlvHgt": 86, "wtem": 16.2, "slntQty": 33.1})
    if request.url.path.endswith("/OceansWemoObvpRtmInfo"):
        assert params["rtm_wq_wtch_sta_cd"] == "SEA3003"
        return xml_reply(f"<rtmWqWtchStaCd>SEA3003</rtmWqWtchStaCd><rtmWqDoxn>6.7</rtmWqDoxn><rtmWqWtchDtlDt>{NOW.isoformat()}</rtmWqWtchDtlDt>")
    operation = params["id"]
    station = {"sta_cde": "FIX1", "sta_nam_kor": "테스트 정점", "lat": 34.785, "lon": 128.407}
    if operation == "risaCode":
        return json_reply({**station, "sur_dep": 2})
    if operation == "risaList":
        return json_reply(
            {"sta_cde": "FIX1", "obs_lay": "2", "obs_dat": NOW.date().isoformat(), "obs_tim": NOW.strftime("%H:%M:%S"), "wtr_tmp": 80},
            {"sta_cde": "FIX1", "obs_lay": "1", "obs_dat": NOW.date().isoformat(), "obs_tim": NOW.strftime("%H:%M:%S"), "wtr_tmp": 15.1},
        )
    if operation == "cooCode":
        return json_reply(station)
    if operation == "cooList":
        assert params["sdate"] <= params["edate"]
        return json_reply({"sta_cde": "FIX1", "obs_date": NOW.strftime("%Y%m%d"), "wtr_tmp": 14.3})
    if operation == "redtideList":
        return json_reply({"cod_news": "TEST-BULLETIN", "day_report": NOW.date().isoformat()})
    if operation == "redtideDetail":
        return json_reply({"txt_breaking": f"테스트 특보 {SECRET}", "Item2": {"txt_seas": "테스트 해역"}})
    if operation == "femoSeaList":
        earlier = NOW - timedelta(days=55)
        return json_reply({"FISHERY": "테스트 조사", "LOCATION_POINT": 1, "LATITUDE": 34.785, "LONGITUDE": 128.407,
                           "DATE_Y": earlier.year, "DATE_M": earlier.month, "DATE_D": earlier.day,
                           "TEMP_S": 19.1, "SAL_S": 31.2, "DO_S": 8.1})
    pytest.fail("정의되지 않은 모의 요청")


@pytest.mark.parametrize("code,state", [(401, "auth"), (403, "auth"), (429, "quota"), (500, "upstream"), (302, "upstream")])
def test_http_failures(code, state):
    assert parse_reply(httpx.Response(code), NOW).state == state


@pytest.mark.parametrize("body,state", [
    (b"<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>", "auth"),
    (b"<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>22</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>", "quota"),
    (b"<response><header><resultCode>03</resultCode></header></response>", "empty"),
    (b"<response><header><resultCode>00</resultCode></header><body><items/></body></response>", "empty"),
    (b"<html>error</html>", "format"),
    (b"<!DOCTYPE x [<!ENTITY foo 'bar'>]><x/>", "format"),
    (b'{"response":{"header":{"resultCode":"00"},"body":{}}}', "format"),
    (b'{"response":{"header":{"resultCode":"00"},"body":{"totalCount":0}}}', "empty"),
])
def test_xml_and_json_statuses(body, state):
    assert parse_reply(httpx.Response(200, content=body), NOW).state == state


def test_no_key_skips_http_and_failures_are_cached(caplog):
    calls = []
    def handler(request):
        calls.append(1)
        raise httpx.ReadTimeout(f"request includes {SECRET}")
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        http = CachedHttp(client)
        assert http.get("https://example.invalid", {}, "").state == "missing_key"
        assert not calls
        assert http.get("https://example.invalid", {}, SECRET).state == "timeout"
        assert http.get("https://example.invalid", {}, SECRET).state == "timeout"
    assert len(calls) == 1
    assert SECRET not in caplog.text


def test_all_six_providers_station_units_no_mixing_and_cache():
    calls = []
    def handler(request):
        calls.append(request.url.path)
        return mock_response(request)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        service = MarineService(Settings("live", dict.fromkeys(KEY_NAMES, SECRET)), client)
        farms = get_snapshot().farms
        data = service.collect(list(farms))
        count = len(calls)
        assert service.collect(list(farms)) is data
        assert len(calls) == count
    assert len(data.statuses) == 6
    assert all(status.callSucceeded and status.dataReceived for status in data.statuses)
    by_id = {status.id: status for status in data.statuses}
    assert by_id["mof"].status == "unmatched"
    assert by_id["mof"].latestObservedAt == NOW
    assert data.latest(farms[0])["temperature"].value == 15.1
    tide = data.latest(farms[0])["tide"]
    assert tide.value == 0.86 and tide.station.code == "DT_0014" and tide.unit == "m"
    assert "oxygen" not in data.latest(farms[0])
    assert data.latest(farms[0], "survey")["oxygen"].value == 8.1
    assert data.history(farms[0])[0].value == 14.3
    assert data.notices[0].areas == ["테스트 해역"]
    assert SECRET not in data.notices[0].model_dump_json()
    assert SECRET not in str([status.model_dump() for status in data.statuses])


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize("configured", [False, True])
async def test_live_routes_do_not_substitute_demo(monkeypatch, configured):
    keys = {"KHOA_API_KEY": SECRET} if configured else {}
    def no_key_handler(request):
        pytest.fail("미설정 API가 호출되었습니다.")
    with httpx.Client(transport=httpx.MockTransport(mock_response if configured else no_key_handler)) as upstream:
        service = MarineService(Settings("live", keys), upstream)
        monkeypatch.setattr("app.marine.integration.get_service", lambda: service)
        monkeypatch.setattr("app.routers.monitoring.get_service", lambda: service)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://example.test") as client:
            live = (await client.get("/api/farms/tongyeong/environment")).json()
            risk = (await client.get("/api/farms/tongyeong/risk")).json()
            forecast = (await client.get("/api/farms/tongyeong/forecast")).json()
            sources = (await client.get("/api/sources")).json()
            alerts = (await client.get("/api/alerts")).json()
            chat = (await client.post("/api/chat", json={"farmId": "tongyeong", "question": "수온"})).json()
    assert live["meta"]["isDemo"] is False
    assert live["data"]["temperature"] == (16.2 if configured else None)
    assert live["data"]["redTide"] is None
    assert live["data"]["oxygen"] is None
    assert risk["data"]["risk"] == "unknown"
    assert forecast["data"]["forecast"] == [] and forecast["data"]["method"] == "observed-only"
    assert {item["farmId"] for item in alerts["data"]} == ({"geoje", "yeosu", "busan"} if configured else set())
    assert all(item["id"].startswith("live-") for item in alerts["data"])
    assert chat["data"]["mode"] == "live-summary-unverified"
    assert sum(item["keyConfigured"] for item in sources["data"]) == int(configured)
    assert all(SECRET not in str(payload) for payload in (live, risk, forecast, sources, chat))

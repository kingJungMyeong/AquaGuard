from datetime import timedelta

import httpx
import pytest

from app.data.provider import get_snapshot
from app.main import app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as session:
        yield session


@pytest.mark.parametrize(("path", "key"), [
    ("/api/health", "status"),
    ("/api/farms", None),
    ("/api/farms/tongyeong", "id"),
    ("/api/farms/tongyeong/environment", "temperature"),
    ("/api/farms/tongyeong/risk", "risk"),
    ("/api/farms/tongyeong/forecast", "forecast"),
    ("/api/species", "rules"),
    ("/api/alerts", None),
])
async def test_get_endpoints_use_demo_metadata(client, path, key):
    response = await client.get(path)
    assert response.status_code == 200
    payload = response.json()
    assert payload["meta"] == {
        "source": "aquaguard-demo",
        "isDemo": True,
        "observedAt": "2026-08-18T14:30:00+09:00",
        "referenceAt": "2026-08-18T14:30:00+09:00",
        "freshness": "current",
        "dataStatus": "complete",
        "missingFields": [],
    }
    assert key in payload["data"] if key else isinstance(payload["data"], list)


async def test_farms_preserve_demo_values_and_default_risks(client):
    farms = (await client.get("/api/farms")).json()["data"]
    assert [farm["id"] for farm in farms] == ["tongyeong", "geoje", "yeosu", "wando", "busan"]
    assert [farm["risk"] for farm in farms] == ["caution", "normal", "danger", "normal", "caution"]
    assert farms[0]["temperature"] == 26.4
    assert farms[0]["coordinates"] == [34.785, 128.407]
    forecast = (await client.get("/api/farms/tongyeong/forecast")).json()["data"]
    assert len(forecast["observed"]) == len(forecast["forecast"]) == 7
    assert forecast["method"] == "demo-example"


@pytest.mark.parametrize("suffix", ["", "/environment", "/risk", "/forecast"])
async def test_missing_farm_returns_404(client, suffix):
    response = await client.get("/api/farms/unknown" + suffix)
    assert response.status_code == 404
    assert response.json()["detail"] == "양식장을 찾을 수 없습니다."


async def test_risk_changes_with_species_without_changing_farm_default(client):
    selected = (await client.get("/api/farms/tongyeong/risk", params={"species": "참돔"})).json()["data"]
    assert selected["risk"] == "normal"
    assert selected["species"] == "참돔"
    default = (await client.get("/api/farms/tongyeong/risk")).json()["data"]
    assert default["risk"] == "caution"
    assert default["species"] == "우럭"


async def test_species_catalog_lists_four_unvalidated_rules(client):
    catalog = (await client.get("/api/species")).json()["data"]
    assert [rule["species"] for rule in catalog["rules"]] == ["우럭", "광어", "참돔", "굴"]
    assert catalog["rules"][0]["temperatureDanger"] == 28
    assert "가상 기준" in catalog["note"]


async def test_invalid_species_is_rejected(client):
    response = await client.get("/api/farms/tongyeong/risk", params={"species": "미등록"})
    assert response.status_code == 422


async def test_alerts_can_be_filtered_and_are_sorted(client):
    alerts = (await client.get("/api/alerts")).json()["data"]
    assert [alert["id"] for alert in alerts] == ["temp-1", "oxygen-1", "red-1"]
    filtered = (await client.get("/api/alerts", params={"farm_id": "busan"})).json()["data"]
    assert [alert["id"] for alert in filtered] == ["red-1"]
    assert (await client.get("/api/alerts", params={"farm_id": "unknown"})).status_code == 404


async def test_chat_describes_selected_farm_and_species(client):
    response = await client.post("/api/chat", json={"farmId": "tongyeong", "species": "참돔", "question": " 향후 수온 추세는? "})
    assert response.status_code == 200
    payload = response.json()
    assert payload["meta"]["isDemo"] is True
    assert payload["data"]["mode"] == "demo-rules"
    answer = payload["data"]["answer"]
    for text in ("통영 산양 양식장 · 참돔", "26.7~28.0°C", "정상", "6.2 mg/L", "확인해 주세요"):
        assert text in answer


@pytest.mark.parametrize(("farm_id", "question", "status"), [
    ("unknown", "위험도", 404),
    ("geoje", "   ", 422),
    ("geoje", "가" * 301, 422),
])
async def test_chat_rejects_invalid_requests(client, farm_id, question, status):
    assert (await client.post("/api/chat", json={"farmId": farm_id, "question": question})).status_code == status


async def test_missing_and_stale_metadata_is_propagated(client, monkeypatch):
    seed = get_snapshot()
    farm = seed.farms[0].model_copy(update={"temperature": None, "observed": ()})
    modified = seed.model_copy(update={"farms": (farm,), "referenceAt": seed.referenceAt + timedelta(hours=7)})
    monkeypatch.setitem(app.dependency_overrides, get_snapshot, lambda: modified)

    environment = (await client.get("/api/farms/tongyeong/environment")).json()
    assert environment["data"]["temperature"] is None
    assert environment["meta"]["missingFields"] == ["temperature"]
    assert environment["meta"]["dataStatus"] == "partial"
    assert environment["meta"]["freshness"] == "stale"

    risk = (await client.get("/api/farms/tongyeong/risk")).json()
    assert risk["data"]["risk"] == "unknown"
    assert risk["data"]["missingRequiredFields"] == ["temperature"]
    assert (await client.get("/api/farms/tongyeong/forecast")).json()["meta"]["missingFields"] == ["observed"]
    assert (await client.get("/api/farms")).json()["data"][0]["risk"] == "unknown"


async def test_docs_and_openapi_routes(client):
    assert (await client.get("/docs")).status_code == 200
    paths = (await client.get("/openapi.json")).json()["paths"]
    assert {"/api/database/status", "/api/farms/{farm_id}/archive", "/api/health"} <= paths.keys()
    status = (await client.get("/api/database/status")).json()["data"]
    assert status == {"state": "disabled", "counts": None, "errors": []}

from datetime import datetime

from sqlalchemy.exc import OperationalError

from app.data.provider import get_snapshot
from app.database import repository
from app.marine.service import LiveData
from app.marine.types import KST, Observation, Station


def test_saved_observation_is_stale_even_when_recent():
    farm = get_snapshot().farms[0]
    now = datetime.now(KST)
    station = Station(code="test", name="test", latitude=farm.coordinates[0],
                      longitude=farm.coordinates[1], catalog="test")
    old = Observation(metric="temperature", value=16, unit="°C", source="khoa",
                      observedAt=now, collectedAt=now, station=station, storedFallback=True)
    live = LiveData([], now)
    live.observations = [old]
    assert live.latest(farm)["temperature"].freshness == "stale"
    assert live.latest(farm)["temperature"].storedFallback is True
    live.observations = [old, old.model_copy(update={"storedFallback": False, "value": 17})]
    assert live.latest(farm)["temperature"].value == 17


def test_failed_storage_is_visible_without_breaking_application(monkeypatch):
    def fail():
        raise OperationalError(None, None, RuntimeError("private test value"))

    monkeypatch.setattr(repository, "enabled", lambda: True)
    monkeypatch.setattr(repository, "sessions", fail)
    monkeypatch.setattr(repository, "failures", set())
    assert repository.perform("조회 검사", lambda connection: None, default=[]) == []
    result = repository.database_status()
    assert result["state"] == "unavailable"
    assert "조회 검사" in result["errors"]
    assert "private" not in str(result)


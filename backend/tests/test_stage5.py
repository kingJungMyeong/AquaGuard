from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from app.data.provider import get_snapshot
from app.marine.integration import FarmEnvironment
from app.marine.prediction import candidates, evaluate
from app.marine.types import KST, Reading, RedTideNotice, Station
from app.services.live_risk import assess_live

NOW = datetime(2026, 11, 29, 12, tzinfo=KST)
FARM = get_snapshot().farms[0]
SITE = Station(code="test", name="테스트 관측소", latitude=34.8, longitude=128.4, catalog="https://example.invalid")


def environment(value, freshness="current", notices=None):
    return FarmEnvironment(readings={"temperature": Reading(
        metric="temperature", value=value, unit="°C", source="test", station=SITE,
        observedAt=NOW, collectedAt=NOW, distanceKm=1, freshness=freshness,
    )}, notices=notices)


@pytest.mark.parametrize("species,temp,kind,level", [
    ("우럭", 29, "high_temperature", "danger"),
    ("광어", 4, "low_temperature", "danger"),
    ("참돔", 19, "low_temperature", "caution"),
    ("굴", 27, "high_temperature", "danger"),
    ("굴", 5, "low_temperature", "danger"),
])
def test_species_temperature_boundaries(species, temp, kind, level):
    result = assess_live(FARM, species, environment(temp), NOW)
    assert result.risk == level
    evidence = next(item for item in result.evidence if item.kind == kind)
    assert evidence.value == temp and evidence.sourceUrl and evidence.threshold is not None
    assert "low_oxygen" in result.missingRequiredFields


def test_missing_and_stale_data_cannot_produce_normal_or_danger():
    assert assess_live(FARM, "우럭", environment(17), NOW).risk == "unknown"
    assert assess_live(FARM, "우럭", environment(32, "stale"), NOW).risk == "unknown"
    assert assess_live(FARM, "우럭", FarmEnvironment(), NOW).risk == "unknown"


def test_red_tide_uses_time_and_geometry_and_preserves_multiple_risks():
    ring = [(128.3, 34.7), (128.5, 34.7), (128.5, 34.9), (128.3, 34.9), (128.3, 34.7)]
    notice = RedTideNotice(code="fixture", reportDate=NOW.date(), source="fixture", collectedAt=NOW,
                          areas=["테스트"], stage="경보", issuedAt=NOW - timedelta(hours=1),
                          validUntil=NOW + timedelta(hours=1), polygons=[ring])
    combined = assess_live(FARM, "우럭", environment(29, notices=[notice]), NOW)
    assert {factor.metric for factor in combined.factors} == {"temperature", "redTide"}
    for variant in (notice.model_copy(update={"polygons": []}),
                    notice.model_copy(update={"endedAt": NOW}),
                    notice.model_copy(update={"validUntil": None})):
        assert assess_live(FARM, "우럭", environment(17, notices=[variant]), NOW).risk == "unknown"


def test_model_never_uses_observations_after_origin():
    history = pd.Series(range(30), dtype=float)
    modified = history.copy()
    modified.iloc[21:] = -9999
    for name, values in candidates(history, 20).items():
        assert list(values) == list(candidates(modified, 20)[name])


def test_time_split_and_7_day_release_for_clean_trend():
    start = date(2026, 9, 1)
    points = tuple((start + timedelta(days=i), 21 - i * .05) for i in range(90))
    result = evaluate(points, "test", "테스트", start + timedelta(days=90))
    assert result.samples == 90 and result.selected == "linear-trend"
    assert len(result.scores) == 21 and len(result.days) == 7
    assert all(day.value is not None for day in result.days)
    assert max(score.mae for score in result.scores if score.model == result.selected) == 0
    assert evaluate(points[:30], "test", "테스트", start + timedelta(days=30)).days == []

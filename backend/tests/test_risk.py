from datetime import datetime, timedelta, timezone

import pytest

from app.models.monitoring import Environment
from app.services.risk import assess_risk, observation_freshness

REFERENCE = datetime(2026, 8, 18, 5, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize(("temperature", "oxygen", "expected"), [
    (25.9, 5.0, "normal"),
    (26.0, 5.0, "caution"),
    (28.0, 5.0, "danger"),
    (25.9, 4.0, "caution"),
    (25.9, 3.9, "danger"),
])
def test_demo_threshold_boundaries(temperature, oxygen, expected):
    environment = Environment(temperature=temperature, oxygen=oxygen, redTide="미발생")
    assert assess_risk(environment, "우럭", "current").risk == expected


def test_multiple_causes_and_missing_field_do_not_hide_risk():
    environment = Environment(temperature=None, oxygen=3.0, redTide="예비주의")
    result = assess_risk(environment, "우럭", "current")
    assert result.risk == "danger"
    assert [factor.metric for factor in result.factors] == ["oxygen", "redTide"]
    assert result.missingRequiredFields == ["temperature"]
    assert len(result.reasons) == 3


def test_missing_required_field_prevents_normal():
    result = assess_risk(Environment(oxygen=8, redTide="미발생"), "우럭", "current")
    assert result.risk == "unknown"
    assert result.missingRequiredFields == ["temperature"]


@pytest.mark.parametrize(("age", "expected"), [
    (None, "unknown"),
    (timedelta(minutes=-1), "stale"),
    (timedelta(hours=6), "current"),
    (timedelta(hours=6, seconds=1), "stale"),
])
def test_freshness_uses_reference_time(age, expected):
    observed_at = None if age is None else REFERENCE - age
    assert observation_freshness(observed_at, REFERENCE) == expected


def test_stale_observation_has_no_current_risk_grade():
    result = assess_risk(Environment(temperature=32, oxygen=3, redTide="발생"), "우럭", "stale")
    assert result.risk == "unknown"
    assert result.factors == []

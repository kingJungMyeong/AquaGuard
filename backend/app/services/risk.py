from datetime import datetime, timedelta

from app.models.monitoring import (
    Environment, Freshness, RiskAssessment, RiskFactor, RiskLevel, Species, SpeciesRule,
)

DEMO_RULES = {
    species: SpeciesRule(
        species=species,
        temperatureCaution=temperature,
        temperatureDanger=temperature + 2,
        oxygenCaution=oxygen,
        oxygenDanger=oxygen - 1,
    )
    for species, temperature, oxygen in (
        ("우럭", 26, 5.0),
        ("광어", 25, 5.0),
        ("참돔", 28, 4.8),
        ("굴", 25, 4.5),
    )
}
DEMO_RULE_NOTE = "화면 검증을 위한 가상 기준입니다. 실제 양식장 운영 기준으로 사용할 수 없습니다."
MAX_OBSERVATION_AGE = timedelta(hours=6)
RISK_LABELS = {"normal": "정상", "caution": "주의", "danger": "위험", "unknown": "판단 보류"}


def observation_freshness(observed_at: datetime | None, reference_at: datetime) -> Freshness:
    if observed_at is None:
        return "unknown"
    age = reference_at - observed_at
    return "current" if timedelta(0) <= age <= MAX_OBSERVATION_AGE else "stale"


def assess_risk(environment: Environment, species: Species, freshness: Freshness) -> RiskAssessment:
    missing = [
        field for field in ("temperature", "oxygen", "redTide")
        if getattr(environment, field) is None
    ]
    if freshness != "current":
        reasons = ["관측 시각이 없거나 기준 시각의 허용 범위(6시간)를 벗어나 판단을 보류합니다."]
        if missing:
            reasons.append("일부 필수 테스트 데이터가 비어 있습니다.")
        return RiskAssessment(
            species=species, risk="unknown", reasons=reasons, factors=[], missingRequiredFields=missing,
        )

    rule = DEMO_RULES[species]
    temperature, oxygen, red_tide = environment.temperature, environment.oxygen, environment.redTide
    factors = []
    if temperature is not None and temperature >= rule.temperatureCaution:
        factors.append(RiskFactor(
            metric="temperature",
            severity="danger" if temperature >= rule.temperatureDanger else "caution",
            reason=f"수온 {temperature:.1f}°C가 {species} 데모 주의 기준({rule.temperatureCaution:g}°C) 이상입니다.",
        ))
    if oxygen is not None and oxygen < rule.oxygenCaution:
        factors.append(RiskFactor(
            metric="oxygen",
            severity="danger" if oxygen < rule.oxygenDanger else "caution",
            reason=f"용존산소 {oxygen:.1f} mg/L가 {species} 데모 주의 기준({rule.oxygenCaution:.1f} mg/L) 미만입니다.",
        ))
    if red_tide and red_tide != "미발생":
        factors.append(RiskFactor(
            metric="redTide", severity="danger" if red_tide == "발생" else "caution",
            reason=f"적조 {red_tide} 시나리오입니다.",
        ))

    factors.sort(key=lambda factor: factor.severity != "danger")
    risk: RiskLevel = "normal"
    if factors:
        risk = factors[0].severity
    elif missing:
        risk = "unknown"

    reasons = [factor.reason for factor in factors]
    if missing:
        reasons.append("일부 필수 테스트 데이터가 비어 있습니다.")
    if not reasons:
        reasons.append("수온·용존산소·적조가 데모 기준 범위에 있습니다.")
    return RiskAssessment(
        species=species, risk=risk, reasons=reasons, factors=factors, missingRequiredFields=missing,
    )

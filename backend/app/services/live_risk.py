import json
from functools import lru_cache
from pathlib import Path

from app.models.monitoring import RiskAssessment, RiskEvidence, RiskFactor

METRICS = {
    "high_temperature": "고수온", "low_temperature": "저수온", "rapid_temperature": "급격한 수온 변화",
    "low_oxygen": "저산소", "red_tide": "적조 특보", "salinity": "염분 이상",
}


@lru_cache(maxsize=1)
def references():
    return json.loads((Path(__file__).resolve().parents[1] / "data" / "risk_references.json").read_text(encoding="utf-8"))


def inside(point, ring):
    if len(ring) < 4 or ring[0] != ring[-1]:
        return False
    y, x = point
    contained = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            contained = not contained
    return contained


def red_tide_status(farm, notices, now):
    levels = {"예비특보": 1, "주의보": 1, "경보": 2}
    active = [n for n in notices if n.stage in levels and n.issuedAt is not None and n.validUntil is not None
              and n.issuedAt <= now < n.validUntil and (n.endedAt is None or now < n.endedAt)
              and any(inside(farm.coordinates, ring) for ring in n.polygons)]
    return max(active, key=lambda item: levels[item.stage], default=None)


def assess_live(farm, species, environment, now):
    species = species or farm.species
    ref = references()["species"][species]
    readings = environment.readings or {}
    temp = readings.get("temperature")
    evidence = []
    factors = []
    if temp is None or temp.freshness != "current":
        for kind in ("high_temperature", "low_temperature"):
            evidence.append(RiskEvidence(kind=kind, status="unknown", value=temp.value if temp else None,
                                         freshness=temp.freshness if temp else "unknown",
                                         detail="최신 관측소 수온이 없거나 오래됐습니다."))
    else:
        opt_low, opt_high = ref["optimal"]
        limit_low, limit_high = ref["limits"]
        for kind, warning, danger, outside, at_limit, direction in (
            ("high_temperature", opt_high, limit_high, temp.value > opt_high, temp.value >= limit_high, "상한"),
            ("low_temperature", opt_low, limit_low, temp.value < opt_low, temp.value <= limit_low, "하한"),
        ):
            level = "danger" if at_limit else "caution" if outside else "normal"
            detail = f"{METRICS[kind]} 참고 판정 · 인근 {temp.station.name} {temp.value:.1f}°C, {species} 적정 {direction} {warning:g}°C, 한계 {direction} {danger:g}°C"
            evidence.append(RiskEvidence(kind=kind, status=level, value=temp.value, unit="°C", threshold=danger if at_limit else warning,
                                         freshness="current", sourceTitle=ref["title"], sourceUrl=ref["url"], detail=detail))
            if level != "normal":
                factors.append(RiskFactor(metric="temperature", severity=level, reason=detail))

    evidence.append(RiskEvidence(kind="rapid_temperature", status="unknown",
                                 value=environment.dailyTemperatureChange, unit="°C/일",
                                 freshness="historical" if environment.dailyTemperatureChange is not None else "unknown",
                                 detail="동일 조위관측소의 연속 일평균 차이입니다. 어종별 급변 기준은 미확정입니다."))
    for kind, key, label in (
        ("low_oxygen", "oxygen", "현재 적용 가능한 최신 산소 관측과 양식 조건이 확인되지 않음"),
        ("salinity", "salinity", "확인된 해역 값에 적용할 사육조건·노출시간별 기준 미확정"),
    ):
        reading = readings.get(key)
        evidence.append(RiskEvidence(kind=kind, status="unknown", value=reading.value if reading else None,
                                     unit=reading.unit if reading else None, freshness=reading.freshness if reading else "unknown",
                                     detail=label))

    notice = red_tide_status(farm, environment.notices or [], now)
    red = references()["redTide"]
    if notice:
        level = "danger" if notice.stage == "경보" else "caution"
        detail = f"적조 {notice.stage} 발령 구역에 시연 위치가 포함됩니다."
        evidence.append(RiskEvidence(kind="red_tide", status=level, detail=detail, freshness="current",
                                     sourceTitle=red["title"], sourceUrl=red["responseUrl"]))
        factors.append(RiskFactor(metric="redTide", severity=level, reason=detail))
    else:
        evidence.append(RiskEvidence(kind="red_tide", status="unknown", detail="현재 적용 해역·유효 시각을 확정할 수 없습니다.",
                                     sourceTitle=red["title"], sourceUrl=red["responseUrl"]))

    factors.sort(key=lambda f: f.severity != "danger")
    missing = [item.kind for item in evidence if item.status == "unknown"]
    risk = factors[0].severity if factors else "unknown" if missing else "normal"
    reasons = [item.reason for item in factors]
    if not reasons:
        reasons.append("확인된 항목에서 주의·위험 신호가 없습니다. 미확인 항목은 별도로 표시합니다." if missing
                       else "확인한 기준을 모두 충족했습니다.")
    return RiskAssessment(
        species=species, risk=risk, reasons=reasons, factors=factors, missingRequiredFields=missing, evidence=evidence,
        limitations=[ref["conditions"], "실제 양식장 수온·수심·사육 환경은 현장 측정으로 확인해야 합니다."],
        checks=["현장 수온과 용존산소를 측정하고 관측소의 위치·수심·시각을 확인해 주세요.",
                "현재 적용되는 적조 특보와 지역기관의 대응 안내를 확인해 주세요."],
    )

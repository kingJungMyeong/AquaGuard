import re

from app.models.monitoring import ChatAnswer, ChatRequest, FarmRecord, Freshness
from app.services.risk import RISK_LABELS, assess_risk


def display(value: float | None, unit: str) -> str:
    return f"{value:g}{unit}" if value is not None else "자료 없음"


def answer_question(request: ChatRequest, farm: FarmRecord, freshness: Freshness) -> ChatAnswer:
    species = request.species or farm.species
    assessment = assess_risk(farm, species, freshness)
    readings = (
        f"테스트 관측값은 수온 {display(farm.temperature, '°C')}, "
        f"용존산소 {display(farm.oxygen, ' mg/L')}, 염분 {display(farm.salinity, ' psu')}, "
        f"조위 {display(farm.tide, ' m')}, 적조 {farm.redTide or '자료 없음'}입니다."
    )
    if freshness != "current":
        readings += " 관측 시각과 자료 신선도를 확인해 주세요."

    forecast = [value for value in farm.forecast if value is not None]
    trend = "표시할 예시 예측값이 없습니다."
    if forecast:
        trend = f"향후 7일 예시 수온은 {min(forecast):.1f}~{max(forecast):.1f}°C입니다."
        if len(farm.forecast) == 7 and farm.forecast[-1] is not None and farm.temperature is not None:
            change = farm.forecast[-1] - farm.temperature
            trend += f" 7일 후 예시와 마지막 관측의 차이는 {change:+.1f}°C입니다."

    risk = f"현재 데모 판정은 '{RISK_LABELS[assessment.risk]}'입니다. {' '.join(assessment.reasons)}"
    check = "관측 시각과 누락 항목을 먼저 확인해 주세요."
    if assessment.risk in ("caution", "danger"):
        check = "알림 시각과 관측값을 확인하고 실제 대응 전 최신 현장 측정값과 기관 특보를 대조해 주세요."

    sections = [risk, readings, trend]
    if re.search("예측|추세|오르|향후", request.question):
        sections = [trend, risk, readings]
    elif re.search("산소|적조|조위|염분|관측|수온", request.question):
        sections = [readings, risk, trend]
    answer = "\n".join([f"{farm.name} · {species} 기준", *sections, check])
    return ChatAnswer(farmId=farm.id, species=species, answer=answer)

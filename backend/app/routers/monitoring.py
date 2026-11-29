from datetime import datetime
from typing import Annotated, get_args

from fastapi import APIRouter, Depends, HTTPException

from app.agent.config import config as agent_config
from app.agent.ollama import status as agent_status
from app.agent.service import respond
from app.agent.tools import FarmTools
from app.data.provider import MonitoringSnapshot, get_snapshot
from app.database.readings import farm_archive
from app.database.repository import database_status, write_alerts
from app.marine.integration import FarmEnvironment, get_live, live_environment, live_forecast, live_metadata, live_risk
from app.marine.service import PROVIDERS, LiveData, get_service
from app.marine.types import KST, SourceStatus
from app.models.monitoring import (
    ApiResponse, ChatAnswer, ChatRequest, DataMetadata, Environment, FarmAlert, FarmIdentity,
    FarmRecord, FarmSummary, Forecast, RiskAssessment, Species, SpeciesCatalog,
)
from app.services.chat import answer_question
from app.services.live_risk import assess_live, red_tide_status
from app.services.risk import DEMO_RULE_NOTE, DEMO_RULES, assess_risk, observation_freshness

router = APIRouter(prefix="/api")
Snapshot = Annotated[MonitoringSnapshot, Depends(get_snapshot)]


def load_live(snapshot: Snapshot):
    return get_live(snapshot.farms)


Live = Annotated[LiveData | None, Depends(load_live)]


def mode_metadata(snapshot: MonitoringSnapshot):
    if get_service().settings.mode == "live":
        return live_metadata(LiveData([], datetime.now(KST)))
    return metadata(snapshot)



def metadata(
    snapshot: MonitoringSnapshot, missing_fields: list[str] | None = None, *, has_data: bool = True,
) -> DataMetadata:
    missing = missing_fields or []
    return DataMetadata(
        observedAt=snapshot.observedAt,
        referenceAt=snapshot.referenceAt,
        freshness=observation_freshness(snapshot.observedAt, snapshot.referenceAt),
        dataStatus="missing" if not has_data else "partial" if missing else "complete",
        missingFields=missing,
    )


def require_farm(snapshot: MonitoringSnapshot, farm_id: str) -> FarmRecord:
    farm = snapshot.find_farm(farm_id)
    if farm is None:
        raise HTTPException(status_code=404, detail="양식장을 찾을 수 없습니다.")
    return farm


def forecast_missing_fields(farm: FarmRecord) -> list[str]:
    return [
        name for name, values in (("observed", farm.observed), ("forecast", farm.forecast))
        if len(values) < 7 or any(value is None for value in values)
    ]


@router.get("/health", summary="백엔드 상태 확인")
def health(snapshot: Snapshot) -> ApiResponse[dict[str, str]]:
    return ApiResponse(meta=mode_metadata(snapshot), data={"status": "ok"})


@router.get("/database/status", summary="저장소 연결과 저장 건수")
def storage_status(snapshot: Snapshot):
    return ApiResponse(meta=mode_metadata(snapshot), data=database_status())


@router.get("/farms/{farm_id}/archive", summary="양식장 인근 수온·예측·알림 이력")
def storage_archive(farm_id: str, snapshot: Snapshot):
    farm = require_farm(snapshot, farm_id)
    meta = mode_metadata(snapshot)
    data = None if meta.isDemo else farm_archive(farm, datetime.now(KST), limit=30)
    return ApiResponse(meta=meta, data=data)


@router.get("/farms", summary="전체 양식장 목록")
def farms(snapshot: Snapshot, live: Live) -> ApiResponse[list[FarmSummary]]:
    if live is not None:
        summary = []
        readings = []
        missing = []
        for farm in snapshot.farms:
            values = live.latest(farm)
            environment = Environment(**{field: item.value for field, item in values.items()})
            summary.append(FarmSummary(**FarmIdentity.model_validate(farm.model_dump()).model_dump(),
                                       **environment.model_dump(), risk=live_risk(farm, None, live_environment(live, farm), live.now).risk))
            readings.extend(values.values())
            missing.extend(f"{farm.id}.{field}" for field in environment.missing_fields())
        return ApiResponse(meta=live_metadata(live, missing=missing, has_data=bool(readings), readings=readings), data=summary)
    freshness = observation_freshness(snapshot.observedAt, snapshot.referenceAt)
    summary = [
        FarmSummary(**farm.model_dump(), risk=assess_risk(farm, farm.species, freshness).risk)
        for farm in snapshot.farms
    ]
    missing = [f"{farm.id}.{field}" for farm in snapshot.farms for field in farm.missing_fields()]
    return ApiResponse(meta=metadata(snapshot, missing, has_data=bool(summary)), data=summary)


@router.get("/farms/{farm_id}", summary="양식장 상세 정보")
def farm_detail(farm_id: str, snapshot: Snapshot) -> ApiResponse[FarmIdentity]:
    farm = require_farm(snapshot, farm_id)
    identity = FarmIdentity.model_validate(farm.model_dump())
    return ApiResponse(meta=mode_metadata(snapshot), data=identity)


@router.get("/farms/{farm_id}/environment", summary="양식장 해양환경 정보")
def environment(farm_id: str, snapshot: Snapshot, live: Live) -> ApiResponse[FarmEnvironment]:
    farm = require_farm(snapshot, farm_id)
    if live is not None:
        data = live_environment(live, farm)
        readings = (data.readings or {}).values()
        return ApiResponse(meta=live_metadata(live, missing=Environment.model_validate(data.model_dump()).missing_fields(),
                                              has_data=bool(data.readings), readings=readings), data=data)
    data = FarmEnvironment.model_validate(farm.model_dump())
    missing = Environment.model_validate(data.model_dump()).missing_fields()
    return ApiResponse(meta=metadata(snapshot, missing, has_data=len(missing) < len(Environment.model_fields)), data=data)


@router.get("/farms/{farm_id}/risk", summary="양식장 위험도 분석")
def risk(farm_id: str, snapshot: Snapshot, live: Live, species: Species | None = None) -> ApiResponse[RiskAssessment]:
    farm = require_farm(snapshot, farm_id)
    if live is not None:
        environment = live_environment(live, farm)
        analysis = live_risk(farm, species, environment, live.now)
        return ApiResponse(meta=live_metadata(live, missing=analysis.missingRequiredFields,
                                              has_data=bool(environment.readings),
                                              readings=(environment.readings or {}).values()), data=analysis)
    freshness = observation_freshness(snapshot.observedAt, snapshot.referenceAt)
    analysis = assess_risk(farm, species or farm.species, freshness)
    missing = analysis.missingRequiredFields
    return ApiResponse(meta=metadata(snapshot, missing, has_data=len(missing) < 3), data=analysis)


@router.get("/farms/{farm_id}/forecast", summary="양식장 수온 관측과 예측")
def forecast(farm_id: str, snapshot: Snapshot, live: Live) -> ApiResponse[Forecast]:
    farm = require_farm(snapshot, farm_id)
    if live is not None:
        data = live_forecast(live, farm)
        missing = ["observed"] if any(value is None for value in data.observed) else []
        if len(data.forecast) < 7 or any(value is None for value in data.forecast):
            missing.append("forecast")
        return ApiResponse(meta=live_metadata(live, missing=missing, has_data=bool(data.history),
                                              readings=data.history), data=data)
    has_data = any(value is not None for value in (*farm.observed, *farm.forecast))
    data = Forecast(observed=farm.observed, forecast=farm.forecast)
    return ApiResponse(meta=metadata(snapshot, forecast_missing_fields(farm), has_data=has_data), data=data)


@router.get("/species", summary="어종 목록과 검증 전 데모 기준")
def species_catalog(snapshot: Snapshot) -> ApiResponse[SpeciesCatalog]:
    data = SpeciesCatalog(rules=list(DEMO_RULES.values()), note=DEMO_RULE_NOTE)
    return ApiResponse(meta=mode_metadata(snapshot), data=data)


def live_alert_items(snapshot, live, farm_id, *, persist=False):
    items = []
    for farm in snapshot.farms:
        if farm_id is not None and farm.id != farm_id:
            continue
        environment = live_environment(live, farm)
        assessment = (live_risk(farm, None, environment, live.now) if persist
                      else assess_live(farm, None, environment, live.now))
        for factor in assessment.factors:
            reading = (environment.readings or {}).get(factor.metric)
            if reading:
                observed = reading.observedAt
            elif factor.metric == "redTide":
                notice = red_tide_status(farm, environment.notices or [], live.now)
                if not notice or notice.issuedAt is None:
                    continue
                observed = notice.issuedAt
            else:
                continue
            items.append(FarmAlert(id=f"live-{farm.id}-{factor.metric}-{int(observed.timestamp())}",
                                   farmId=farm.id, title=f"{farm.city} · 관측 참고 알림",
                                   detail=factor.reason, happenedAt=observed,
                                   severity=factor.severity, kind=factor.metric))
    return sorted(items, key=lambda item: item.happenedAt, reverse=True)


@router.get("/alerts", summary="위험 테스트 알림 목록")
def alerts(snapshot: Snapshot, live: Live, farm_id: str | None = None) -> ApiResponse[list[FarmAlert]]:
    if farm_id is not None:
        require_farm(snapshot, farm_id)
    if live is not None:
        items = live_alert_items(snapshot, live, farm_id, persist=True)
        write_alerts(items)
        return ApiResponse(meta=live_metadata(live), data=items)
    result = sorted(
        (alert for alert in snapshot.alerts if farm_id is None or alert.farmId == farm_id),
        key=lambda alert: alert.happenedAt,
        reverse=True,
    )
    return ApiResponse(meta=metadata(snapshot), data=result)


@router.get("/agent/status", summary="Ollama 연결과 모델 상태")
def ai_agent_status():
    try:
        return agent_status(agent_config())
    except ValueError:
        return {"enabled": False, "connected": False, "installed": False, "state": "configuration", "model": None, "context": None}


@router.post("/chat", summary="양식장 AI 상담")
def chat(request: ChatRequest, snapshot: Snapshot, live: Live) -> ApiResponse[ChatAnswer]:
    farm = require_farm(snapshot, request.farmId)
    if live is not None:
        environment = live_environment(live, farm)
        readings = environment.readings or {}
        requested_species = [name for name in get_args(Species) if name in request.question]
        species = requested_species[0] if len(requested_species) == 1 else request.species
        tools = FarmTools(snapshot, live, farm, species, lambda farm_id: live_alert_items(snapshot, live, farm_id))
        agent = respond(tools, request)
        if agent is not None:
            result = ChatAnswer(farmId=farm.id, species=species or farm.species, **agent)
            missing = Environment.model_validate(environment.model_dump()).missing_fields()
            return ApiResponse(meta=live_metadata(live, missing=missing, has_data=bool(readings),
                                                  readings=readings.values()), data=result)
        labels = {"temperature": "수온", "oxygen": "용존산소", "salinity": "염분", "tide": "조위"}
        values = " / ".join(f"{labels[field]} {item.value:g} {item.unit} ({item.station.name})"
                            for field, item in readings.items())
        answer = f"{farm.name} · 인근 관측소 자료 요약 (규칙 기반, 검증 전)\n"
        answer += values or "확인할 수 있는 인근 관측자료가 없습니다."
        assessment = live_risk(farm, request.species, environment, live.now)
        answer += "\n" + " ".join(assessment.reasons)
        answer += "\n현장 관측과 공식 적조 특보를 확인해 주세요."
        result = ChatAnswer(farmId=farm.id, species=request.species or farm.species,
                            answer=answer, mode="live-summary-unverified")
        missing = Environment.model_validate(environment.model_dump()).missing_fields()
        return ApiResponse(meta=live_metadata(live, missing=missing, has_data=bool(readings),
                                              readings=readings.values()), data=result)
    freshness = observation_freshness(snapshot.observedAt, snapshot.referenceAt)
    result = answer_question(request, farm, freshness)
    environment_missing = farm.missing_fields()
    missing = [*environment_missing, *forecast_missing_fields(farm)]
    has_data = len(environment_missing) < len(Environment.model_fields) or any(value is not None for value in (*farm.observed, *farm.forecast))
    return ApiResponse(meta=metadata(snapshot, missing, has_data=has_data), data=result)

@router.get("/sources", summary="공공데이터 공급처 연결 상태")
def sources(snapshot: Snapshot, live: Live) -> ApiResponse[list[SourceStatus]]:
    if live is not None:
        return ApiResponse(meta=live_metadata(live), data=live.statuses)
    settings = get_service().settings
    statuses = [
        SourceStatus(id=provider.ID, name=provider.NAME, keyConfigured=bool(settings.keys.get(key_name)),
                     callSucceeded=None, dataReceived=False, status="demo",
                     message="데모 모드에서는 기관 API를 호출하지 않습니다.")
        for key_name, provider in PROVIDERS
    ]
    return ApiResponse(meta=metadata(snapshot), data=statuses)

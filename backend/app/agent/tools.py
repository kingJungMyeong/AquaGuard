from dataclasses import dataclass, field
from typing import Annotated, get_args

from pydantic import BaseModel, ConfigDict, Field

from app.agent.knowledge import search
from app.database.readings import daily_history, stored_alerts
from app.marine.integration import live_environment, live_forecast
from app.marine.types import KST, Reading
from app.models.monitoring import Species
from app.services.live_risk import assess_live, red_tide_status

LEVELS = {"normal": "정상", "caution": "주의", "danger": "위험", "unknown": "판단 보류"}
MEASUREMENTS = {"temperature": "수온", "oxygen": "용존산소", "salinity": "염분", "tide": "조위"}
FACTORS = {"high_temperature": "고수온", "low_temperature": "저수온", "rapid_temperature": "급격한 수온 변화",
           "low_oxygen": "저산소", "red_tide": "적조 특보", "salinity": "염분 이상"}
SOURCES = {
    "khoa": ("국립해양조사원 조위관측 API", "https://www.data.go.kr/data/15155508/openapi.do"),
    "mof": ("해양수산부 해양수질 API", "https://www.data.go.kr/data/15127779/openapi.do"),
    "nifs": ("국립수산과학원 해양관측·적조 API", "https://www.nifs.go.kr/openApi/actionOpenapiInfoList.do"),
}
Short = Annotated[str, Field(min_length=1, max_length=100)]


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid")


class One(Empty):
    farm_id: Short | None = Field(default=None, description="farm identifier, omit for current selection")


class ArchiveOption(One):
    include_history: bool = Field(default=False, description="Include stored history only if explicitly requested.")

class Many(Empty):
    farm_ids: list[Short] = Field(min_length=2, max_length=5, description="farm identifiers to compare")


class Query(Empty):
    query: Short


TOOLS = {
    "get_farm_list": (Empty, "List available farms and IDs only."),
    "get_farm_environment": (ArchiveOption, "Current water temperature, dissolved oxygen, salinity, tide and station times. For past recorded water temperature explicitly set include_history. 수온, 용존산소, 염분, 조위, 과거 수온 기록."),
    "analyze_farm_risk": (One, "Risk level and reason at ONE farm. 위험 단계, 주의 이유."),
    "get_temperature_forecast": (One, "Future 1 to 7 day water temperature. 앞으로, 예측, 추세."),
    "get_redtide_status": (One, "Current official red tide applicability, alerts, or unknown. 적조, 특보."),
    "get_risk_alerts": (ArchiveOption, "Current registered species risk alerts; omit farm_id for ALL and highest-risk queries. Set include_history only when asked for alert history. 가장 주의, 알림 이력."),
    "search_aquaculture_guidelines": (Query, "Search verified guidance for actions or checks. 저수온 대응, 무엇을 확인, 관리 요령."),
    "compare_farms": (Many, "Compare environment and risks for TWO or more named farms. 비교."),
}


def specifications(names):
    return [{"type": "function", "function": {"name": name, "description": TOOLS[name][1],
             "parameters": TOOLS[name][0].model_json_schema()}} for name in names]


def stamp(value):
    return value.astimezone(KST).strftime("%Y-%m-%d %H:%M KST")


def sources_for(readings):
    return list(dict.fromkeys(SOURCES.get(item.source, SOURCES["nifs"]) for item in readings))


@dataclass
class Block:
    title: str
    lines: list[str]
    sources: list[tuple[str, str]] = field(default_factory=list)
    farms: tuple[str, ...] = ()
    observations: list[tuple[str, str, Reading]] = field(default_factory=list)


class FarmNotFound(Exception):
    pass


class FarmTools:
    def __init__(self, snapshot, live, selected, species, alerts):
        self.snapshot, self.live, self.selected, self.species, self.alerts = snapshot, live, selected, species, alerts

    def farm(self, identifier):
        if identifier is None:
            return self.selected
        key = identifier.strip().casefold()
        for farm in self.snapshot.farms:
            if key in (farm.id, farm.city, farm.name):
                return farm
        raise FarmNotFound

    def risk(self, farm, environment):
        return assess_live(farm, self.species, environment, self.live.now)

    def observations(self, farm, environment):
        return [(farm.id, metric, reading) for metric, reading in (environment.readings or {}).items()]

    def environment_line(self, farm):
        environment = live_environment(self.live, farm)
        readings = environment.readings or {}
        measurements = []
        for metric, label in MEASUREMENTS.items():
            item = readings.get(metric)
            if item is None:
                measurements.append(f"{label} 자료 없음")
                continue
            age = " · API 실패 시 저장 자료" if item.storedFallback else " · 오래된 자료" if item.freshness != "current" else ""
            measurements.append(f"{label} {item.value:g} {item.unit} ({item.station.name}, {stamp(item.observedAt)}{age})")
        return environment, " / ".join(measurements), sources_for(readings.values())

    def execute(self, name, args):
        if name == "get_farm_list":
            return Block("등록 양식장", [f"{f.name} ({f.id}) · {f.species}" for f in self.snapshot.farms])
        if name == "search_aquaculture_guidelines":
            records = search(args.query)
            return Block("공식 관리 지침",
                         [f"{item['topic']} · {item['text']} 적용 조건은 {item['conditions']}입니다." for item in records]
                         or ["질문에 바로 적용할 공식 자료를 찾지 못했습니다."],
                         [(f"{item['agency']} · {item['title']}", item["url"]) for item in records])
        if name == "get_risk_alerts":
            farm = self.farm(args.farm_id) if args.farm_id is not None else None
            if getattr(args, "include_history", False):
                items = stored_alerts(farm.id if farm else None, limit=7)
                lines = [f"{item.title} · {LEVELS[item.severity]} · {item.detail} · {stamp(item.happenedAt)}"
                         for item in items or []]
                return Block("저장된 위험 알림 이력", lines or [("저장소를 조회할 수 없습니다." if items is None
                            else "보관된 위험 알림이 없습니다.")], farms=(farm.id,) if farm else ())
            items = self.alerts(farm.id if farm else None)
            if not items:
                return Block("현재 위험 알림", ["표시할 현재 관측 기반 알림이 없습니다. 판단 보류 항목은 별도로 확인해 주세요."],
                             farms=(farm.id,) if farm else ())
            top = "위험" if any(item.severity == "danger" for item in items) else "주의"
            highest = [item for item in items if LEVELS[item.severity] == top]
            names = ", ".join(dict.fromkeys(self.farm(item.farmId).city for item in highest))
            lines = [f"현재 확인된 알림 중 가장 높은 단계는 {top}입니다. 해당 양식장 지역은 {names}입니다.",
                     *[f"{item.title} · {LEVELS[item.severity]} · {item.detail} · {stamp(item.happenedAt)}" for item in items],
                     "같은 단계 안에서 개별 양식장 우선순위를 정할 근거는 없습니다."]
            refs = []
            for farm_id in dict.fromkeys(item.farmId for item in items):
                site = self.farm(farm_id)
                env = live_environment(self.live, site)
                refs.extend(sources_for((env.readings or {}).values()))
                refs.extend((e.sourceTitle, e.sourceUrl) for e in assess_live(site, None, env, self.live.now).evidence
                            if e.sourceTitle and e.sourceUrl and e.status in ("caution", "danger"))
            return Block("현재 위험 알림", lines, refs,
                         farms=(farm.id,) if farm else ())
        if name == "compare_farms":
            farms = [self.farm(item) for item in dict.fromkeys(args.farm_ids)]
            if len({farm.id for farm in farms}) < 2:
                raise FarmNotFound
            lines, refs, observations = [], [], []
            for farm in farms:
                environment, summary, citations = self.environment_line(farm)
                assessments = [assess_live(farm, species, environment, self.live.now) for species in get_args(Species)]
                levels = " / ".join(f"{result.species} {LEVELS[result.risk]}" for result in assessments)
                lines.append(f"{farm.name} · {levels} · {summary}")
                refs.extend(citations)
                refs.extend((e.sourceTitle, e.sourceUrl) for result in assessments for e in result.evidence
                            if e.sourceTitle and e.sourceUrl and e.value is not None)
                observations.extend(self.observations(farm, environment))
            return Block("인근 관측소 자료 비교", lines, refs, tuple(f.id for f in farms), observations)

        farm = self.farm(args.farm_id)
        ids = (farm.id,)
        if name == "get_farm_environment":
            if getattr(args, "include_history", False):
                values = daily_history(farm, self.live.now, 90)
                if values == []:
                    values = daily_history(farm, self.live.now, 90, source=None)
                recent = (values or [])[-7:]
                lines = [f"{stamp(item.observedAt)} · {item.station.name} · {item.value:g} {item.unit}"
                         for item in recent]
                return Block("저장된 일별 수온 이력", lines or [("저장소를 조회할 수 없습니다." if values is None
                             else "조회 기간 내 가까운 관측소의 저장 수온이 없습니다.")], sources_for(recent), ids)
            environment, summary, citations = self.environment_line(farm)
            return Block(f"{farm.name} 인근 관측소", [summary, "양식장 내부 센서 측정값은 제공되지 않습니다."],
                         citations, ids, self.observations(farm, environment))
        if name == "analyze_farm_risk":
            env = live_environment(self.live, farm)
            risk = self.risk(farm, env)
            lines = [f"{risk.species} 기준 현재 종합 위험도는 **{LEVELS[risk.risk]}**입니다.", *risk.reasons]
            if risk.missingRequiredFields:
                lines.append("미확인 항목 · " + ", ".join(FACTORS.get(key, key) for key in risk.missingRequiredFields))
            recorded = (env.readings or {}).get("temperature")
            if recorded:
                lines.append(f"인근 {recorded.station.name} 수온 {recorded.value:g} {recorded.unit} · {stamp(recorded.observedAt)}")
            lines.extend(risk.checks[:1])
            return Block(f"{farm.name} 위험도", lines, sources_for((env.readings or {}).values()) +
                         [(e.sourceTitle, e.sourceUrl) for e in risk.evidence if e.sourceTitle and e.sourceUrl and e.value is not None],
                         ids, self.observations(farm, env))
        if name == "get_temperature_forecast":
            forecast = live_forecast(self.live, farm, persist=False)
            evaluation = forecast.evaluation
            if not evaluation or not any(item.value is not None for item in evaluation.days):
                return Block(f"{farm.name} 수온 예측", ["예측 판단 보류 · 사용할 수 있는 모델 예측값이 없습니다."], farms=ids)
            result = [f"{item.day:%m-%d} · {item.value:.2f}°C (참고 범위 {item.lower:.2f}~{item.upper:.2f}°C)"
                      if item.value is not None else f"{item.day:%m-%d} · 예측 보류" for item in evaluation.days]
            models = {"linear-trend": "선형회귀 추세", "persistence": "최근값 유지", "moving-average": "이동평균"}
            return Block(f"{farm.name} 수온 모델 예측",
                         [f"{evaluation.stationName} 일평균 · 기준일 {evaluation.dataEnd} · {models.get(evaluation.selected, '선택 모델')}",
                          *result, "인근 관측소 일평균 모델 예측이며, 위 범위는 오차 기반 참고 범위입니다."],
                         [SOURCES["khoa"]], ids)
        if name == "get_redtide_status":
            notice = red_tide_status(farm, self.live.notices, self.live.now)
            detail = (f"적용 해역과 유효 시각이 확인된 특보는 {notice.stage}입니다. 발령 {stamp(notice.issuedAt)}."
                      if notice else "적조 확인 불가 · 이 위치에 적용되는 공식 해역 경계와 유효 시각이 확인되지 않았습니다.")
            return Block(f"{farm.name} 적조 상태", [detail], [SOURCES["nifs"]], ids)
        raise ValueError("허용되지 않는 도구")

from typing import Annotated, Generic, Literal, TypeVar

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

from app.marine.types import Reading
from app.models.prediction import PredictionEvaluation

Species = Literal["우럭", "광어", "참돔", "굴"]
RiskLevel = Literal["normal", "caution", "danger", "unknown"]
RedTide = Literal["미발생", "예비주의", "발생"]
Freshness = Literal["current", "stale", "unknown"]
TemperatureSeries = Annotated[tuple[float | None, ...], Field(max_length=7)]
T = TypeVar("T")


class DataMetadata(BaseModel):
    source: Literal["aquaguard-demo", "public-marine"] = "aquaguard-demo"
    isDemo: bool = True
    observedAt: AwareDatetime | None
    referenceAt: AwareDatetime
    freshness: Freshness
    dataStatus: Literal["complete", "partial", "missing"]
    missingFields: list[str]


class ApiResponse(BaseModel, Generic[T]):
    meta: DataMetadata
    data: T


class FarmIdentity(BaseModel):
    id: str
    name: str
    city: str
    location: str
    coordinates: tuple[float, float]
    species: Species


class Environment(BaseModel):
    temperature: float | None = None
    oxygen: float | None = None
    salinity: float | None = None
    redTide: RedTide | None = None
    tide: float | None = None

    def missing_fields(self) -> list[str]:
        return [field for field, value in self.model_dump().items() if value is None]


class Forecast(BaseModel):
    observed: TemperatureSeries = ()
    forecast: TemperatureSeries = ()
    method: Literal["demo-example", "observed-only", "validated-model"] = "demo-example"
    windowEnd: AwareDatetime | None = None
    history: list[Reading] = Field(default_factory=list)
    evaluation: PredictionEvaluation | None = None


class FarmRecord(FarmIdentity, Environment):
    observed: TemperatureSeries = ()
    forecast: TemperatureSeries = ()


class FarmSummary(FarmIdentity, Environment):
    risk: RiskLevel


class FarmAlert(BaseModel):
    id: str
    farmId: str
    title: str
    detail: str
    happenedAt: AwareDatetime
    severity: Literal["caution", "danger"]
    kind: Literal["temperature", "oxygen", "redTide"]


class RiskFactor(BaseModel):
    metric: Literal["temperature", "oxygen", "redTide"]
    severity: Literal["caution", "danger"]
    reason: str


class RiskEvidence(BaseModel):
    kind: str
    status: RiskLevel
    detail: str
    value: float | None = None
    unit: str | None = None
    threshold: float | None = None
    freshness: str = "unknown"
    sourceTitle: str | None = None
    sourceUrl: str | None = None


class RiskAssessment(BaseModel):
    species: Species
    risk: RiskLevel
    reasons: list[str]
    factors: list[RiskFactor]
    missingRequiredFields: list[str]
    evidence: list[RiskEvidence] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    checks: list[str] = Field(default_factory=list)


class SpeciesRule(BaseModel):
    species: Species
    temperatureCaution: float
    temperatureDanger: float
    oxygenCaution: float
    oxygenDanger: float


class SpeciesCatalog(BaseModel):
    rules: list[SpeciesRule]
    note: str


class ChatRequest(BaseModel):
    farmId: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    species: Species | None = None
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    previousQuestions: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]] = Field(default_factory=list, max_length=3)


class ChatSource(BaseModel):
    title: str
    url: str


class ChatToolCall(BaseModel):
    name: str
    farmIds: list[str]
    outcome: Literal["ok", "not-found", "error"]


class ChatExecution(BaseModel):
    framework: Literal["LangGraph"]
    integration: Literal["LangChain"]
    model: str | None = None
    steps: list[str]
    rounds: int
    limitations: list[str]
    fallbackToolCalls: list[ChatToolCall]


class ChatAnswer(BaseModel):
    farmId: str
    species: Species
    answer: str
    mode: Literal["demo-rules", "live-summary-unverified", "ollama-tools", "rules-fallback"] = "demo-rules"
    model: str | None = None
    sources: list[ChatSource] = Field(default_factory=list)
    toolCalls: list[ChatToolCall] = Field(default_factory=list)
    fallbackReason: str | None = None
    elapsedMs: int | None = None
    execution: ChatExecution | None = None

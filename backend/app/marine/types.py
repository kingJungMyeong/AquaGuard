from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field

KST = timezone(timedelta(hours=9))
METRICS = {"temperature": "°C", "oxygen": "mg/L", "salinity": "psu", "tide": "m", "redTide": None}


class Station(BaseModel):
    code: str
    name: str
    latitude: float
    longitude: float
    catalog: str


class Observation(BaseModel):
    metric: str
    value: float
    unit: str
    source: str
    observedAt: datetime
    collectedAt: datetime
    station: Station
    depthM: float | None = None
    storedFallback: bool = False
    precision: Literal["instant", "day"] = "instant"
    kind: Literal["realtime", "daily", "survey"] = "realtime"


class Reading(Observation):
    distanceKm: float
    freshness: Literal["current", "stale", "historical"]


class RedTideNotice(BaseModel):
    code: str
    reportDate: date
    source: str
    collectedAt: datetime
    areas: list[str]
    bulletin: str | None = None
    densities: list[float] = Field(default_factory=list)
    stage: Literal["예비특보", "주의보", "경보"] | None = None
    issuedAt: datetime | None = None
    validUntil: datetime | None = None
    endedAt: datetime | None = None
    polygons: list[list[tuple[float, float]]] = Field(default_factory=list)


class SourceStatus(BaseModel):
    id: str
    name: str
    keyConfigured: bool
    callSucceeded: bool | None
    dataReceived: bool
    fields: list[str] = Field(default_factory=list)
    latestObservedAt: datetime | None = None
    latestDate: date | None = None
    httpStatuses: list[int] = Field(default_factory=list)
    resultCodes: list[str] = Field(default_factory=list)
    status: str
    message: str


@dataclass
class Batch:
    status: SourceStatus
    observations: list[Observation] = field(default_factory=list)
    notices: list[RedTideNotice] = field(default_factory=list)

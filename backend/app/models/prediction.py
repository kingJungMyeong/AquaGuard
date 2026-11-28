from datetime import date

from pydantic import BaseModel, Field


class Score(BaseModel):
    model: str
    horizon: int
    mae: float
    rmse: float
    samples: int


class PredictionDay(BaseModel):
    day: date
    horizon: int
    value: float | None
    lower: float | None
    upper: float | None
    halfWidth: float | None
    validationSamples: int


class PredictionEvaluation(BaseModel):
    stationCode: str
    stationName: str
    source: str = "khoa"
    dataStart: date
    dataEnd: date
    samples: int
    missingDays: int
    testStart: date | None = None
    testEnd: date | None = None
    selected: str | None = None
    scores: list[Score] = Field(default_factory=list)
    days: list[PredictionDay] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

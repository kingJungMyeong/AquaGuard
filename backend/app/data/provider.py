from functools import lru_cache
from pathlib import Path

from pydantic import AwareDatetime, BaseModel

from app.models.monitoring import FarmAlert, FarmRecord


class MonitoringSnapshot(BaseModel):
    observedAt: AwareDatetime | None
    referenceAt: AwareDatetime
    farms: tuple[FarmRecord, ...]
    alerts: tuple[FarmAlert, ...]

    def find_farm(self, farm_id: str) -> FarmRecord | None:
        return next((farm for farm in self.farms if farm.id == farm_id), None)


@lru_cache(maxsize=1)
def get_snapshot() -> MonitoringSnapshot:
    fixture = Path(__file__).with_name("demo.json")
    return MonitoringSnapshot.model_validate_json(fixture.read_text(encoding="utf-8"))

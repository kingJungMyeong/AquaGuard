from datetime import datetime, time, timedelta

from app.marine.history import archived_history
from app.marine.prediction import forecast_for
from app.database.repository import forecast_evaluation, saved_risk, write_forecast, write_risk
from app.services.live_risk import assess_live
from app.marine.service import LiveData, get_service
from app.marine.types import KST, Reading, RedTideNotice
from app.models.monitoring import DataMetadata, Environment, FarmRecord, Forecast


class FarmEnvironment(Environment):
    readings: dict[str, Reading] | None = None
    surveys: dict[str, Reading] | None = None
    notices: list[RedTideNotice] | None = None
    dailyTemperatureChange: float | None = None


def get_live(farms):
    service = get_service()
    return service.collect(list(farms)) if service.settings.mode == "live" else None


def live_metadata(live: LiveData, *, missing=(), has_data=True, readings=()):
    items = list(readings)
    return DataMetadata(
        source="public-marine", isDemo=False, observedAt=max((item.observedAt for item in items), default=None),
        referenceAt=live.now,
        freshness="current" if any(item.freshness == "current" for item in items)
        else "stale" if any(item.freshness == "stale" for item in items) else "unknown",
        dataStatus="missing" if not has_data else "partial" if missing else "complete",
        missingFields=list(missing),
    )


def live_environment(live: LiveData, farm: FarmRecord):
    readings = live.latest(farm)
    recent = archived_history(farm, live.now, days=4)
    change = None
    if len(recent) >= 2 and (recent[-1].observedAt.date() - recent[-2].observedAt.date()).days == 1:
        change = round(recent[-1].value - recent[-2].value, 2)
    return FarmEnvironment(
        **{field: item.value for field, item in readings.items()},
        readings=readings, surveys=live.latest(farm, "survey"), notices=live.notices, dailyTemperatureChange=change,
    )


def live_risk(farm, species, environment, now, *, read_saved=False):
    result = assess_live(farm, species, environment, now)
    fingerprint = write_risk(farm, result, environment, now)
    return saved_risk(farm.id, result.species, fingerprint, result) if read_saved else result


def live_forecast(live, farm, *, persist=True):
    evaluation = forecast_for(farm, live.now)
    predicted = tuple(item.value for item in evaluation.days) if evaluation else ()
    released = any(value is not None for value in predicted)
    if evaluation:
        retained = archived_history(farm, live.now, days=91)
        if retained and persist:
            run_id = write_forecast(evaluation, retained[0].station, live.now)
            evaluation = forecast_evaluation(run_id, evaluation)
        end = evaluation.dataEnd
        start = end - timedelta(days=6)
        history = [item for item in retained if start <= item.observedAt.astimezone(KST).date() <= end]
    else:
        history = live.history(farm)
        end = live.now.date()
    days = {item.observedAt.astimezone(KST).date(): item.value for item in history}
    window = [end - timedelta(days=offset) for offset in range(6, -1, -1)]
    values = tuple(days.get(day) for day in window)
    return Forecast(observed=values, forecast=predicted if released else (),
                    method="validated-model" if released else "observed-only",
                    windowEnd=datetime.combine(end, time.min, KST), history=history, evaluation=evaluation)

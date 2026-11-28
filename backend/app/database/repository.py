import hashlib
import json
from threading import Lock

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.database import schema as db
from app.database.connection import enabled, sessions
from app.marine.types import KST

failures = set()
failure_lock = Lock()


def perform(operation, action, default=None, *, strict=False):
    if not enabled():
        return default
    try:
        with sessions().begin() as session:
            result = action(session)
    except (SQLAlchemyError, ValueError):
        with failure_lock:
            failures.add(operation)
        if strict:
            raise SystemExit(f"PostgreSQL 작업 실패 ({operation})") from None
        return default
    with failure_lock:
        failures.discard(operation)
    return result


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def save(session, table, rows, *, update=None):
    if not rows:
        return
    keys = [col.name for col in table.primary_key]
    unique = {tuple(row[key] for key in keys): row for row in rows}
    ordered = [unique[key] for key in sorted(unique)]
    for start in range(0, len(ordered), 500):
        query = insert(table).values(ordered[start:start + 500])
        if update:
            query = query.on_conflict_do_update(index_elements=keys,
                set_={name: query.excluded[name] for name in update},
                where=query.excluded.collected_at > table.c.collected_at)
        else:
            query = query.on_conflict_do_nothing(index_elements=keys)
        session.execute(query)


def station_row(station):
    return {"catalog": station.catalog, "code": station.code, "identity": station.model_dump(mode="json")}


def save_collection(data):
    def write(session):
        save(session, db.source_status, [
            dict(source=status.id, collected_at=data.now, status=status.model_dump(mode="json"))
            for status in data.statuses
        ], update=("collected_at", "status"))
        save(session, db.stations, [station_row(item.station) for item in data.observations])
        save(session, db.observations, [
            dict(source=item.source, catalog=item.station.catalog, station_code=item.station.code,
                 metric=item.metric, observed_at=item.observedAt, collected_at=item.collectedAt,
                 value=item.value, unit=item.unit, depth_m=item.depthM, kind=item.kind,
                 precision=item.precision, depth_key="" if item.depthM is None else str(item.depthM))
            for item in data.observations
        ], update=("value", "unit", "collected_at"))
        save(session, db.redtide, [
            dict(source=item.source, code=item.code, report_date=item.reportDate, collected_at=item.collectedAt,
                 notice=item.model_dump(mode="json")) for item in data.notices
        ], update=("notice", "collected_at"))
        save(session, db.history, [
            dict(source=item.source, catalog=item.station.catalog, station_code=item.station.code,
                 day=item.observedAt.astimezone(KST).date(), observed_at=item.observedAt,
                 collected_at=item.collectedAt, temperature_c=item.value, sample_count=1)
            for item in data.observations if item.kind == "daily" and item.metric == "temperature"
        ])
    perform("공공데이터 저장", write)


def write_risk(farm, result, environment, now):
    payload = result.model_dump(mode="json")
    evidence = {name: [item.source, item.station.code, item.observedAt.isoformat(), item.freshness]
                for name, item in (environment.readings or {}).items()}
    row = dict(farm_id=farm.id, species=result.species, fingerprint=digest([payload, evidence]),
               analyzed_at=now, result=payload)
    perform("위험도 저장", lambda session: save(session, db.risks, [row]))
    return row["fingerprint"]


def saved_risk(farm_id, species, fingerprint, default):
    from app.models.monitoring import RiskAssessment
    payload = perform("위험도 조회", lambda session: session.scalar(
        select(db.risks.c.result).where(db.risks.c.farm_id == farm_id,
                                       db.risks.c.species == species, db.risks.c.fingerprint == fingerprint)))
    return RiskAssessment.model_validate(payload) if payload is not None else default


def write_alerts(items):
    if items:
        perform("알림 저장", lambda session: save(session, db.alerts, [
            dict(id=item.id, farm_id=item.farmId, happened_at=item.happenedAt, alert=item.model_dump(mode="json"))
            for item in items
        ]))


def write_forecast(evaluation, station, now):
    payload = evaluation.model_dump(mode="json")
    run_id = digest([station.catalog, payload])
    def write(session):
        save(session, db.stations, [station_row(station)])
        save(session, db.runs, [dict(id=run_id, catalog=station.catalog, station_code=station.code,
             generated_at=now, data_start=evaluation.dataStart, data_end=evaluation.dataEnd,
             model=evaluation.selected, evaluation=payload)])
        save(session, db.forecasts, [
            dict(run_id=run_id, day=item.day, temperature_c=item.value, prediction=item.model_dump(mode="json"))
            for item in evaluation.days if item.value is not None
        ])
        save(session, db.metrics, [dict(run_id=run_id, **item.model_dump()) for item in evaluation.scores])
    perform("예측 저장", write)
    return run_id


def forecast_evaluation(run_id, default):
    from app.models.prediction import PredictionEvaluation
    payload = perform("예측 조회", lambda session: session.scalar(
        select(db.runs.c.evaluation).where(db.runs.c.id == run_id)))
    return PredictionEvaluation.model_validate(payload) if payload is not None else default


def saved_documents():
    return perform("지식 조회", lambda session: list(session.scalars(
        select(db.knowledge.c.document).order_by(db.knowledge.c.id))))


def database_status():
    if not enabled():
        return {"state": "disabled", "counts": None, "errors": []}
    def count(session):
        session.execute(text("SELECT 1"))
        return {table.name: session.scalar(select(func.count()).select_from(table))
                for table in db.metadata.sorted_tables}
    counts = perform("상태 확인", count)
    with failure_lock:
        errors = sorted(failures)
    return {"state": "unavailable" if counts is None else "degraded" if errors else "connected",
            "counts": counts, "errors": errors}


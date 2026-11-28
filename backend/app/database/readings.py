from datetime import timedelta

from sqlalchemy import and_, func, select

from app.database import schema as db
from app.database.repository import perform
from app.marine.types import KST, Observation, Reading, Station


def joined(table):
    return table.join(db.stations, and_(table.c.catalog == db.stations.c.catalog,
                                       table.c.station_code == db.stations.c.code))


def prior_observations(failed_sources, now):
    if not failed_sources:
        return []
    table = db.observations
    columns = [*table.c, db.stations.c.identity]
    ranked = select(*columns, func.row_number().over(
        partition_by=[table.c.source, table.c.catalog, table.c.station_code, table.c.metric, table.c.depth_key],
        order_by=table.c.observed_at.desc(),
    ).label("rank")).select_from(joined(table)).where(
        table.c.source.in_(failed_sources), table.c.kind == "realtime",
        table.c.observed_at.between(now - timedelta(days=7), now),
    ).subquery()
    rows = perform("이전 관측 조회", lambda session: session.execute(
        select(ranked).where(ranked.c.rank == 1)).mappings().all(), [])
    return [Observation(metric=row["metric"], value=row["value"], unit=row["unit"], source=row["source"],
                        station=Station.model_validate(row["identity"]), observedAt=row["observed_at"].astimezone(KST),
                        collectedAt=row["collected_at"].astimezone(KST), kind=row["kind"],
                        depthM=row["depth_m"], precision=row["precision"], storedFallback=True) for row in rows]


def daily_history(farm, now, days, *, source="khoa"):
    from app.marine.service import RADIUS_KM, distance_km
    table = db.history
    today = now.astimezone(KST).date()
    window = table.c.day.between(today - timedelta(days=days - 1), today)
    query = select(table, db.stations.c.identity).select_from(joined(table)).where(window)
    if source is not None:
        query = query.where(table.c.source == source)
    rows = perform("수온 이력 조회", lambda session: session.execute(
        query.order_by(table.c.day)).mappings().all())
    if rows is None:
        return None
    sites = {(row["source"], row["catalog"], row["station_code"]): Station.model_validate(row["identity"])
             for row in rows}
    distances = {key: distance_km(farm.coordinates, site) for key, site in sites.items()}
    nearest = min(distances, key=lambda key: (distances[key], key), default=None)
    if nearest is None or distances[nearest] > RADIUS_KM:
        return []
    return [Reading(metric="temperature", value=row["temperature_c"], unit="°C", source=row["source"],
                    observedAt=row["observed_at"].astimezone(KST), collectedAt=row["collected_at"].astimezone(KST),
                    station=sites[nearest], precision="day", kind="daily", freshness="historical",
                    distanceKm=round(distances[nearest], 2))
            for row in rows if (row["source"], row["catalog"], row["station_code"]) == nearest]


def alert_rows(session, farm_id, limit):
    query = select(db.alerts.c.alert)
    if farm_id is not None:
        query = query.where(db.alerts.c.farm_id == farm_id)
    return session.scalars(query.order_by(db.alerts.c.happened_at.desc(), db.alerts.c.id).limit(limit)).all()


def stored_alerts(farm_id, limit):
    from app.models.monitoring import FarmAlert
    rows = perform("알림 이력 조회", lambda session: alert_rows(session, farm_id, limit))
    return [FarmAlert.model_validate(item) for item in rows] if rows is not None else None


def farm_archive(farm, now, limit):
    from app.models.monitoring import FarmAlert
    from app.models.prediction import PredictionEvaluation
    daily = daily_history(farm, now, 90)
    if daily == []:
        daily = daily_history(farm, now, 90, source=None)
    def query(session):
        alerts = alert_rows(session, farm.id, limit)
        runs = []
        if daily:
            site = daily[0].station
            runs = session.execute(select(db.runs.c.generated_at, db.runs.c.evaluation)
                                   .where(db.runs.c.catalog == site.catalog, db.runs.c.station_code == site.code)
                                   .order_by(db.runs.c.generated_at.desc(), db.runs.c.id).limit(limit)).all()
        return {"observations": (daily or [])[-limit:][::-1],
                "alerts": [FarmAlert.model_validate(item) for item in alerts],
                "forecasts": [{"generatedAt": recorded.astimezone(KST), "evaluation": PredictionEvaluation.model_validate(item)}
                              for recorded, item in runs]}
    return perform("양식장 이력 조회", query) if daily is not None else None


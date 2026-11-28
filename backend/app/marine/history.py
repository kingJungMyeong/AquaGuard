import argparse
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from time import sleep

import httpx

from app.data.provider import get_snapshot
from app.marine.http import CachedHttp
from app.marine.providers import khoa, nifs_coastal
from app.marine.providers.common import number, timestamp
from app.marine.service import RADIUS_KM, distance_km, matching_stations, station_catalog
from app.marine.types import KST, Reading
from app.settings import read_settings

ARCHIVE = Path(__file__).resolve().parents[2] / "data" / "temperature.sqlite3"
SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_temperature (
    source TEXT NOT NULL, station_code TEXT NOT NULL, day TEXT NOT NULL,
    temperature_c REAL NOT NULL, sample_count INTEGER NOT NULL,
    observed_at TEXT NOT NULL, collected_at TEXT NOT NULL,
    PRIMARY KEY (source, station_code, day)
)
"""


def aggregate_day(reply, day):
    samples = {}
    for row in reply.rows:
        at = timestamp(row.get("obsrvndt"))
        value = number(row.get("wtem"))
        if at is not None and at.astimezone(KST).date() == day and value is not None:
            samples[at] = value
    if not samples:
        return None
    return sum(samples.values()) / len(samples), len(samples), max(samples).isoformat(), reply.collected_at.isoformat()


def archived_history(farm, now, path=ARCHIVE, *, days=7):
    if path == ARCHIVE:
        from app.database.readings import daily_history
        retained = daily_history(farm, now, days)
        if retained:
            return retained
    if not path.is_file():
        return []
    sites = [site for site in station_catalog().get("khoa", []) if distance_km(farm.coordinates, site) <= RADIUS_KM]
    with closing(sqlite3.connect(path)) as db:
        site = next((candidate for candidate in sorted(sites, key=lambda item: distance_km(farm.coordinates, item))
                     if db.execute("SELECT 1 FROM daily_temperature WHERE station_code=? LIMIT 1", (candidate.code,)).fetchone()), None)
        if site is None:
            return []
        rows = db.execute(
            "SELECT temperature_c, observed_at, collected_at FROM daily_temperature "
            "WHERE source=? AND station_code=? AND day BETWEEN ? AND ? ORDER BY day",
            ("khoa", site.code, (now.date() - timedelta(days=days - 1)).isoformat(), now.date().isoformat()),
        ).fetchall()
    return [
        Reading(metric="temperature", value=value, unit="°C", source="khoa",
                observedAt=datetime.fromisoformat(observed), collectedAt=datetime.fromisoformat(collected),
                station=site, precision="day", kind="daily", freshness="historical",
                distanceKm=round(distance_km(farm.coordinates, site), 2))
        for value, observed, collected in rows
    ]


def backfill(http, key, stations, first, last, path=ARCHIVE):
    path.parent.mkdir(parents=True, exist_ok=True)
    outcomes = {}
    with closing(sqlite3.connect(path)) as db:
        db.execute(SCHEMA)
        for site in stations:
            existing = {row[0] for row in db.execute("SELECT day FROM daily_temperature WHERE source=? AND station_code=?", ("khoa", site.code))}
            day = first
            while day <= last:
                if day.isoformat() not in existing:
                    reply = http.get(khoa.URL, {"obsCode": site.code, "reqDate": day.strftime("%Y%m%d"),
                                                "type": "json", "min": 60, "pageNo": 1, "numOfRows": 30},
                                     key, portal=True)
                    sample = aggregate_day(reply, day)
                    state = "saved" if sample else ("empty" if reply.state == "ok" else reply.state)
                    outcomes[state] = outcomes.get(state, 0) + 1
                    if sample:
                        with db:
                            db.execute("INSERT OR IGNORE INTO daily_temperature VALUES (?, ?, ?, ?, ?, ?, ?)",
                                       ("khoa", site.code, day.isoformat(), *sample))
                    if reply.state in {"quota", "auth", "missing_key"}:
                        return outcomes
                    sleep(0.2)
                day += timedelta(days=1)
    return outcomes


def save_coastal(http, key, first, last, path=ARCHIVE):
    if not key:
        return 0
    end = datetime.combine(last, datetime.max.time(), KST)
    result = nifs_coastal.collect(http, key, end, days=(last - first).days + 1)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(SCHEMA)
        db.execute("CREATE TABLE IF NOT EXISTS stations (source TEXT, code TEXT, metadata TEXT, PRIMARY KEY(source, code))")
        prior = db.total_changes
        rows = [item for item in result.observations if first <= item.observedAt.astimezone(KST).date() <= last]
        db.executemany("INSERT OR IGNORE INTO daily_temperature VALUES (?, ?, ?, ?, ?, ?, ?)", (
            ("nifs_coastal", item.station.code, item.observedAt.astimezone(KST).date().isoformat(),
             item.value, 1, item.observedAt.isoformat(), item.collectedAt.isoformat()) for item in rows
        ))
        saved = db.total_changes - prior
        stations = {item.station.code: item.station for item in rows}
        db.executemany("INSERT OR REPLACE INTO stations VALUES (?, ?, ?)", (
            ("nifs_coastal", code, site.model_dump_json()) for code, site in stations.items()
        ))
    return saved


def main():
    parser = argparse.ArgumentParser(description="국립해양조사원 일별 수온 이력 저장")
    parser.add_argument("--days", type=int, choices=range(30, 91), default=30, metavar="30~90")
    parser.add_argument("--source", choices=("all", "khoa", "coastal"), default="all")
    options = parser.parse_args()
    settings = read_settings()
    key = settings.keys["KHOA_API_KEY"]
    if not key and options.source in ("all", "khoa"):
        parser.exit(1, "국립해양조사원 인증키가 설정되지 않았습니다.\n")
    last = datetime.now(KST).date() - timedelta(days=1)
    first = last - timedelta(days=options.days - 1)
    stations = matching_stations(get_snapshot().farms, station_catalog()["khoa"])
    with httpx.Client(timeout=httpx.Timeout(8, connect=3), trust_env=False) as client:
        http = CachedHttp(client)
        if options.source in ("all", "khoa"):
            print("조위관측소 수집 결과", backfill(http, key, stations, first, last))
        if options.source in ("all", "coastal"):
            coastal_key = settings.keys["NIFS_COASTAL_API_KEY"]
            print("연안정지관측 저장 수", save_coastal(http, coastal_key, first, last))
    with closing(sqlite3.connect(ARCHIVE)) as db:
        for row in db.execute("SELECT source, station_code, min(day), max(day), count(*), sum(sample_count) "
                              "FROM daily_temperature WHERE day BETWEEN ? AND ? GROUP BY source, station_code",
                              (first.isoformat(), last.isoformat())):
            print(*row)
    from app.database.connection import enabled
    if enabled():
        from app.database.import_data import import_static
        result = import_static()
        print("PostgreSQL 이전 대상", result["archive_rows"], "관측소 미확인", result["skipped"])


if __name__ == "__main__":
    main()

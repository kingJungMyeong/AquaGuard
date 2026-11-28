import json
import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

from app.agent.knowledge import entries
from app.data.provider import get_snapshot
from app.database import schema as db
from app.database.connection import enabled
from app.database.repository import database_status, digest, perform, save, station_row
from app.marine.history import ARCHIVE
from app.marine.service import station_catalog
from app.marine.types import Station
from app.models.monitoring import FarmIdentity


def archive_rows():
    sites = {(site.catalog, site.code): site for rows in station_catalog().values() for site in rows}
    station_by_source = {(source, site.code): site for source, rows in station_catalog().items() for site in rows}
    history, skipped = [], 0
    if ARCHIVE.is_file():
        with closing(sqlite3.connect(ARCHIVE)) as connection:
            if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='stations'").fetchone():
                for source, code, payload in connection.execute("SELECT source, code, metadata FROM stations"):
                    site = Station.model_validate_json(payload)
                    sites[site.catalog, site.code] = site
                    station_by_source[source, code] = site
            for source, code, day, value, samples, observed, collected in connection.execute(
                "SELECT source, station_code, day, temperature_c, sample_count, observed_at, collected_at "
                "FROM daily_temperature"
            ):
                site = station_by_source.get((source, code))
                if site is None:
                    skipped += 1
                    continue
                history.append(dict(source=source, catalog=site.catalog, station_code=code,
                                    day=date.fromisoformat(day), temperature_c=value, sample_count=samples,
                                    observed_at=datetime.fromisoformat(observed), collected_at=datetime.fromisoformat(collected)))
    return sites.values(), history, skipped


def import_static():
    references = json.loads((Path(__file__).resolve().parents[1] / "data" / "risk_references.json").read_text(encoding="utf-8"))
    rules = [dict(species=species, kind="temperature", version=references["version"], **rule)
             for species, rule in references["species"].items()]
    rules.extend(dict(rule, version=references["version"]) for rule in references["scopedEvidence"])
    rules.extend(dict(species=species, kind="redtide-reference", version=references["version"], **references["redTide"])
                 for species in references["species"])
    farms = [FarmIdentity.model_validate(item.model_dump()) for item in get_snapshot().farms]
    sites, history, skipped = archive_rows()
    def write(session):
        save(session, db.species, [{"name": name} for name in references["species"]])
        save(session, db.farms, [dict(id=item.id, species=item.species, identity=item.model_dump(mode="json")) for item in farms])
        save(session, db.stations, [station_row(site) for site in sites])
        save(session, db.thresholds, [dict(id=digest(rule), species=rule["species"], rule=rule) for rule in rules])
        save(session, db.knowledge, [dict(id=item["id"], document=item) for item in entries()])
        save(session, db.history, history)
    perform("기존 데이터 이전", write, strict=True)
    return {"archive_rows": len(history), "skipped": skipped, "database": database_status()}


if __name__ == "__main__":
    if not enabled():
        raise SystemExit("DB_ENABLED=true 설정이 필요합니다.")
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(import_static(), ensure_ascii=False))


import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from threading import Lock
from time import monotonic

import httpx

from app.database.readings import prior_observations
from app.database.repository import save_collection
from app.marine.http import CachedHttp
from app.marine.providers import khoa, mof, nifs_coastal, nifs_fishery, nifs_realtime, nifs_redtide
from app.marine.types import KST, Reading, Station
from app.models.monitoring import FarmIdentity
from app.settings import Settings, read_settings

RADIUS_KM = 35
REALTIME_MAX_AGE = timedelta(hours=2)
PROVIDERS = (
    ("KHOA_API_KEY", khoa),
    ("MOF_API_KEY", mof),
    ("NIFS_COASTAL_API_KEY", nifs_coastal),
    ("NIFS_REALTIME_API_KEY", nifs_realtime),
    ("NIFS_REDTIDE_API_KEY", nifs_redtide),
    ("NIFS_FISHERY_API_KEY", nifs_fishery),
)


@lru_cache(maxsize=1)
def station_catalog():
    path = Path(__file__).with_name("stations.json")
    sources = json.loads(path.read_text(encoding="utf-8"))
    return {source: [Station.model_validate(row) for row in rows] for source, rows in sources.items()}


def distance_km(coordinates, station):
    lat1, lon1 = map(radians, coordinates)
    lat2, lon2 = radians(station.latitude), radians(station.longitude)
    h = sin((lat2 - lat1) / 2)**2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2)**2
    return 6371.0088 * 2 * asin(sqrt(min(1, h)))


def matching_stations(farms, stations, *, probe=False):
    selected = {}
    for farm in farms:
        closest = min(stations, key=lambda item: distance_km(farm.coordinates, item), default=None)
        if closest and distance_km(farm.coordinates, closest) <= RADIUS_KM:
            selected[closest.code] = closest
    if probe and not selected and stations:
        selected[stations[0].code] = stations[0]
    return list(selected.values())


class LiveData:
    def __init__(self, batches, now):
        self.statuses = [batch.status for batch in batches]
        self.observations = [item for batch in batches for item in batch.observations if item.observedAt <= now]
        self.notices = [item for batch in batches for item in batch.notices]
        self.now = now

    def nearby(self, farm, kind):
        for item in self.observations:
            if item.kind != kind:
                continue
            distance = distance_km(farm.coordinates, item.station)
            if distance > RADIUS_KM:
                continue
            freshness = "historical"
            if kind == "realtime":
                age = self.now - item.observedAt
                freshness = "current" if age <= REALTIME_MAX_AGE and not item.storedFallback else "stale"
            yield Reading(**item.model_dump(), distanceKm=round(distance, 2), freshness=freshness)

    def latest(self, farm, kind="realtime"):
        readings = {}
        for item in self.nearby(farm, kind):
            previous = readings.get(item.metric)
            priority = lambda value: (value.freshness == "stale", value.storedFallback,
                                      value.distanceKm, -value.observedAt.timestamp())
            if previous is None or priority(item) < priority(previous):
                readings[item.metric] = item
        return readings

    def history(self, farm):
        readings = list(self.nearby(farm, "daily"))
        if not readings:
            return []
        nearest = min(readings, key=lambda item: (item.distanceKm, item.station.code)).station.code
        days = {}
        for item in sorted(readings, key=lambda item: item.observedAt):
            if item.station.code == nearest:
                days[item.observedAt.astimezone(KST).date()] = item
        return list(days.values())


class MarineService:
    def __init__(self, settings: Settings, client: httpx.Client):
        self.settings = settings
        self.http = CachedHttp(client)
        self.lock = Lock()
        self.cached_until = 0
        self.cached = None

    def collect(self, farms: list[FarmIdentity], *, probe=False):
        with self.lock:
            if not probe and self.cached and monotonic() < self.cached_until:
                return self.cached
            now = datetime.now(KST)
            catalogs = station_catalog()

            def fetch(entry):
                key_name, provider = entry
                key = self.settings.keys.get(key_name, "")
                if provider.ID in ("khoa", "mof"):
                    sites = matching_stations(farms, catalogs.get(provider.ID, []), probe=probe)
                    return provider.collect(self.http, key, now, sites)
                return provider.collect(self.http, key, now)

            with ThreadPoolExecutor(max_workers=len(PROVIDERS)) as pool:
                data = LiveData(list(pool.map(fetch, PROVIDERS)), now)
            if not probe:
                save_collection(data)
                failures = [item.id for item in data.statuses if item.callSucceeded is False and item.keyConfigured]
                data.observations.extend(prior_observations(failures, now))
                self.cached = data
                self.cached_until = monotonic() + 60
            return data


@lru_cache(maxsize=1)
def get_service():
    return MarineService(read_settings(), httpx.Client(timeout=httpx.Timeout(4, connect=3), trust_env=False))

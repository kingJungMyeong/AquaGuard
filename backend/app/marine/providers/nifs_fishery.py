from datetime import datetime

from app.marine.providers.common import NIFS_DOC, batch, dates, nifs, observation, station
from app.marine.types import KST

ID, NAME = "nifs_fishery", "국립수산과학원 어장환경 정기조사"


def collect(http, key, now):
    reply = nifs(http, key, "femoSeaList", params=dates(now, 93), ttl=21600)
    fields = {"temp_s": ("temperature", "표층 수온"), "sal_s": ("salinity", "표층 염분"), "do_s": ("oxygen", "표층 용존산소")}
    values = []
    for row in reply.rows:
        site = station(row.get("location_point"), row.get("fishery"), row.get("latitude"), row.get("longitude"), NIFS_DOC, key)
        try:
            day = [int(row[field]) for field in ("date_y", "date_m", "date_d")]
            hour, minute = row.get("time_h"), row.get("time_i")
            precision = "instant" if str(hour).isdigit() and str(minute).isdigit() else "day"
            at = datetime(*day, int(hour) if precision == "instant" else 0, int(minute) if precision == "instant" else 0, tzinfo=KST)
        except (KeyError, TypeError, ValueError):
            continue
        for field, (metric, _) in fields.items():
            value = observation(reply, metric, row.get(field), ID, at, site, kind="survey", precision=precision)
            if value:
                values.append(value)
    return batch(ID, NAME, key, [reply], {field: label for field, (_, label) in fields.items()}, observations=values)

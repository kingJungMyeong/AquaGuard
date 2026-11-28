import math
import re
from datetime import datetime, timedelta
from urllib.parse import quote, quote_plus

from app.marine.http import MESSAGES, CachedHttp, Reply, row_list
from app.marine.types import Batch, KST, METRICS, Observation, SourceStatus, Station

NIFS_DOC = "https://www.nifs.go.kr/openApi/actionOpenapiInfoList.do"
NIFS_XML = "https://www.nifs.go.kr/OpenAPI_xml"


def clean_text(value, key=""):
    if not isinstance(value, (str, int, float)):
        return ""
    text = str(value).strip()
    if key:
        for form in {key, quote(key, safe=""), quote_plus(key)}:
            text = text.replace(form, "[숨김]")
    return text


def number(value):
    try:
        parsed = float(value)
        return parsed if math.isfinite(parsed) and parsed not in {-999, -9999, -99999} else None
    except (ValueError, TypeError):
        return None


def timestamp(value):
    text = clean_text(value)
    if text.isascii() and text.isdigit():
        formats = {8: "%Y%m%d", 12: "%Y%m%d%H%M", 14: "%Y%m%d%H%M%S"}
        fmt = formats.get(len(text))
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=KST) if fmt else None
        except ValueError:
            return None
    for fmt in ("%Y/%m/%d %H:%M:%S",
                "%Y-%m-%d %H:%M:%S.%f", "%Y.%m.%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=KST)
        except ValueError:
            pass
    try:
        stamp = datetime.fromisoformat(text)
        return stamp if stamp.tzinfo is not None else stamp.replace(tzinfo=KST)
    except ValueError:
        return None


def coordinate(value):
    decimal = number(value)
    if decimal is not None:
        return decimal
    match = re.fullmatch(r"""\s*(\d{1,3})\s*°\s*(\d{1,2})\s*[´′']\s*(\d{1,2}(?:\.\d+)?)\s*[˝″"]\s*""", clean_text(value))
    if match is None:
        return None
    degree, minute, second = map(float, match.groups())
    if minute >= 60 or second >= 60:
        return None
    return degree + minute / 60 + second / 3600


def station(code, name, lat, lon, catalog, key=""):
    latitude, longitude = coordinate(lat), coordinate(lon)
    if not code or not name or latitude is None or longitude is None:
        return None
    if not (30 <= latitude <= 43 and 120 <= longitude <= 135):
        return None
    return Station(code=clean_text(code, key), name=clean_text(name, key), latitude=latitude, longitude=longitude, catalog=catalog)


def nifs_catalog(reply, key):
    result = {}
    for row in reply.rows:
        item = station(row.get("sta_cde"), row.get("sta_nam_kor"), row.get("lat"), row.get("lon"), NIFS_DOC, key)
        if item:
            result[item.code] = item
    return result


def nifs(http: CachedHttp, key, operation, *, params=None, ttl=300):
    return http.get(NIFS_XML, {"id": operation, **(params or {})}, key, ttl=ttl)


def dates(now, days):
    return {"sdate": (now - timedelta(days=days - 1)).strftime("%Y%m%d"), "edate": now.strftime("%Y%m%d")}


def observation(reply, metric, value, source, at, site, **extra):
    scalar = number(value)
    if site is None or at is None or scalar is None or (metric in {"oxygen", "salinity"} and scalar < 0):
        return None
    return Observation(
        metric=metric, value=scalar, unit=METRICS[metric], source=source,
        observedAt=at, collectedAt=reply.collected_at, station=site, **extra,
    )


def batch(source, name, key, replies, allowed_fields, *, observations=(), notices=(), detail=None, time_field=None, date_field=None, auxiliary=None):
    rows = [row for reply in replies for row in reply.rows]
    states = {reply.state for reply in replies}
    successful = bool(states & {"ok", "empty"})
    failure = next((reply.state for reply in replies if reply.state not in {"ok", "empty"}), None)
    state = "ok" if rows else "empty" if successful else failure or "missing_key"
    report = MESSAGES[state]
    if failure and successful:
        state = "partial"
        report = f"일부 요청 실패 · {MESSAGES[failure]}"
    if rows and not observations and not notices and state == "ok":
        state, report = "unmatched", MESSAGES["unmatched"]
    if auxiliary and auxiliary.state not in {"ok", "empty"}:
        if successful:
            state = "partial"
        report += f" 관측소 목록 · {MESSAGES[auxiliary.state]}"
    if detail:
        report += " " + detail
    present = set().union(*(row.keys() for row in rows))
    observed = [value.observedAt for value in observations if value.precision != "day"]
    if time_field:
        observed += [at for row in rows if (at := timestamp(row.get(time_field))) is not None]
    days = [notice.reportDate for notice in notices]
    if date_field:
        days += [at.date() for row in rows if (at := timestamp(row.get(date_field))) is not None]
    days += [value.observedAt.date() for value in observations if value.precision == "day"]
    return Batch(
        SourceStatus(id=source, name=name, keyConfigured=bool(key),
                     callSucceeded=successful if key else None, dataReceived=bool(rows),
                     fields=[title for field, title in allowed_fields.items() if field in present],
                     latestObservedAt=max(observed, default=None), latestDate=max(days, default=None),
                     httpStatuses=sorted({item.http_status for item in replies if item.http_status is not None}),
                     resultCodes=sorted({item.result_code for item in replies if item.result_code is not None}),
                     status=state, message=report),
        list(observations), list(notices),
    )


def nested_rows(value):
    if isinstance(value, dict):
        for name in ("item", "item2"):
            if name in value:
                return row_list(value[name])
    return row_list(value)


def portal_query(http, url, key, params, ttl=300):
    return http.get(url, params, key, portal=True, ttl=ttl)


def missing_reply(now):
    return Reply("missing_key", [], now)

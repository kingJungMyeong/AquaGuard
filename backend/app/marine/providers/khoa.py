from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from app.marine.providers.common import batch, number, observation, portal_query, timestamp

ID, NAME = "khoa", "국립해양조사원 조위관측소"
URL = "https://apis.data.go.kr/1192136/dtRecent/GetDTRecentApiService"
FIELDS = {"wtem": "수온", "bsctdlvhgt": "조위", "slntqty": "염분", "obsrvndt": "관측 시각"}


def collect(http, key, now, stations):
    if not stations:
        return batch(ID, NAME, key, [], FIELDS, detail="공식 관측소 목록이 필요합니다.")

    def read(site):
        params = {"obsCode": site.code, "reqDate": now.strftime("%Y%m%d"),
                  "type": "json", "pageNo": 1, "numOfRows": 300, "min": 5}
        reply = portal_query(http, URL, key, params)
        if reply.state == "empty" and now.hour < 2:
            params["reqDate"] = (now - timedelta(days=1)).strftime("%Y%m%d")
            reply = portal_query(http, URL, key, params)
        values = []
        for row in reply.rows:
            at = timestamp(row.get("obsrvndt"))
            cm = number(row.get("bsctdlvhgt"))
            for metric, raw in (("temperature", row.get("wtem")), ("salinity", row.get("slntqty")),
                                ("tide", cm / 100 if cm is not None else None)):
                item = observation(reply, metric, raw, ID, at, site)
                if item:
                    values.append(item)
        return reply, values

    with ThreadPoolExecutor(max_workers=5) as pool:
        result = list(pool.map(read, stations))
    return batch(ID, NAME, key, [reply for reply, _ in result], FIELDS,
                 observations=[item for _, values in result for item in values], time_field="obsrvndt")

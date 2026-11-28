from concurrent.futures import ThreadPoolExecutor

from app.marine.providers.common import batch, observation, portal_query, timestamp

ID, NAME = "mof", "해양수산부 해양수질자동측정망"
URL = "https://apis.data.go.kr/1192000/OceansWemoObvpRtmInfoService/OceansWemoObvpRtmInfo"
FIELDS = {"rtmwtchwtem": ("temperature", "수온"), "rtmwqdoxn": ("oxygen", "용존산소"), "rtmwqslnty": ("salinity", "염분")}


def collect(http, key, now, stations):
    def read(site):
        params = {"_type": "xml", "pageNo": 1, "numOfRows": 5}
        if site:
            params.update(rtm_wq_wtch_sta_cd=site.code, numOfRows=100)
        else:
            params["rtm_wq_wtch_sta_cd"] = "SEA3003"  # 첨부 가이드의 부산수영 정점
        reply = portal_query(http, URL, key, params)
        values = []
        for row in reply.rows:
            if not site or row.get("rtmwqwtchstacd") != site.code:
                continue
            at = timestamp(row.get("rtmwqwtchdtldt"))
            for field, (metric, _) in FIELDS.items():
                item = observation(reply, metric, row.get(field), ID, at, site)
                if item:
                    values.append(item)
        return reply, values
    with ThreadPoolExecutor(max_workers=5) as pool:
        result = list(pool.map(read, stations or [None]))
    return batch(ID, NAME, key, [reply for reply, _ in result],
                 {**{field: label for field, (_, label) in FIELDS.items()}, "rtmwqwtchstacd": "관측정점 코드", "rtmwqwtchdtldt": "관측 시각", "rtmwqcndctv": "전기전도도", "ph": "pH", "rtmwqtu": "탁도", "rtmwqbgalgsqy": "남조류량", "rtmwqchpla": "클로로필"},
                 observations=[item for _, values in result for item in values], time_field="rtmwqwtchdtldt",
                 detail=None if stations else "공식 정점 좌표와 관측 단위 확인 전까지 값 표시는 보류합니다.")

from app.marine.providers.common import batch, nifs, nifs_catalog, number, observation, timestamp

ID, NAME = "nifs_realtime", "국립수산과학원 실시간 해양수산환경"


def collect(http, key, now):
    reply = nifs(http, key, "risaList")
    catalog = nifs(http, key, "risaCode", params={"use_yn": "Y"}, ttl=86400) if reply.rows else None
    stations = nifs_catalog(catalog, key) if catalog else {}
    depths = {str(row.get("sta_cde", "")).strip(): number(row.get("sur_dep")) for row in catalog.rows} if catalog else {}
    values = []
    for row in reply.rows:
        code = str(row.get("sta_cde", "")).strip()
        if str(row.get("obs_lay")) != "1" or str(row.get("rpr_yn", "")).upper() == "Y" or str(row.get("repaire_gbn")) == "2":
            continue
        at = timestamp(f"{row.get('obs_dat', '')} {row.get('obs_tim', '')}")
        value = observation(reply, "temperature", row.get("wtr_tmp"), ID, at, stations.get(code), depthM=depths.get(code))
        if value:
            values.append(value)
    return batch(ID, NAME, key, [reply], {"wtr_tmp": "수온", "sta_cde": "관측소 코드", "obs_tim": "관측 시각"},
                 observations=values, auxiliary=catalog)

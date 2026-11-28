from app.marine.providers.common import batch, dates, nifs, nifs_catalog, observation, timestamp

ID, NAME = "nifs_coastal", "국립수산과학원 연안정지관측"


def collect(http, key, now, *, days=7):
    period = dates(now, days)
    reply = nifs(http, key, "cooList", params=period, ttl=3600)
    catalog = nifs(http, key, "cooCode", ttl=86400) if reply.rows else None
    stations = nifs_catalog(catalog, key) if catalog else {}
    values = []
    for row in reply.rows:
        at = timestamp(row.get("obs_dat") or row.get("obs_date"))
        if at is None or not period["sdate"] <= at.strftime("%Y%m%d") <= period["edate"]:
            continue
        value = observation(reply, "temperature", row.get("wtr_tmp"), ID, at,
                            stations.get(str(row.get("sta_cde", "")).strip()), precision="day", kind="daily")
        if value:
            values.append(value)
    return batch(ID, NAME, key, [reply], {"wtr_tmp": "수온", "obs_dat": "관측일", "air_tmp": "기온", "cld_amt_nm": "운량", "wea_con_nm": "천기", "qc_wtr": "수온 QC 플래그"},
                 observations=values, auxiliary=catalog, date_field="obs_dat")

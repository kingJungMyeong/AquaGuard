from app.marine.providers.common import batch, clean_text, dates, nested_rows, nifs, number, timestamp
from app.marine.types import RedTideNotice

ID, NAME = "nifs_redtide", "국립수산과학원 적조정보"


def collect(http, key, now):
    reply = nifs(http, key, "redtideList", params=dates(now, 14), ttl=900)
    recent = {}
    for row in reply.rows:
        at = timestamp(row.get("day_report"))
        code = clean_text(row.get("cod_news"), key)
        if at and code:
            recent[code] = (at, row)
    replies = [reply]
    notices = []
    for code, (at, row) in sorted(recent.items(), key=lambda item: item[1][0], reverse=True)[:3]:
        detail = nifs(http, key, "redtideDetail", params={"cod_news": code}, ttl=3600)
        replies.append(detail)
        bulletin = next((text for item in detail.rows if (text := clean_text(item.get("txt_breaking"), key))), None)
        areas = set()
        densities = set()
        for item in [row, *detail.rows]:
            regions = [*nested_rows(item.get("item2")), item]
            densities.update(value for region in regions for field in ("min_density", "max_density")
                             if (value := number(region.get(field))) is not None and value >= 0)
            areas.update(text for region in regions if (text := clean_text(region.get("txt_seas"), key)))
        notices.append(RedTideNotice(code=code, reportDate=at.date(), source=ID, collectedAt=reply.collected_at,
                                     areas=sorted(areas), bulletin=bulletin, densities=sorted(densities)))
    return batch(ID, NAME, key, replies, {"day_report": "조사일", "txt_seas": "조사해역", "txt_breaking": "특보상황"},
                 notices=notices, date_field="day_report")

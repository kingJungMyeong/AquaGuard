import logging
import re
from dataclasses import dataclass
from datetime import datetime
from threading import Lock
from time import monotonic
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree as ET

import httpx

from app.marine.types import KST

MESSAGES = {
    "missing_key": "인증키가 설정되지 않았습니다.",
    "auth": "인증 또는 활용 권한을 확인해 주세요.",
    "quota": "기관 API 호출 한도를 초과했습니다.",
    "timeout": "기관 API 응답 시간이 초과되었습니다.",
    "upstream": "기관 API에 접속할 수 없거나 서버 오류가 발생했습니다.",
    "invalid_request": "기관 API가 요청 항목을 거절했습니다.",
    "format": "기관 API 응답 형식을 확인할 수 없습니다.",
    "empty": "조회 조건에 해당하는 자료가 없습니다.",
    "ok": "호출 및 자료 수신을 확인했습니다.",
    "unmatched": "자료를 수신했으나 사용 가능한 관측소·시각·값을 연결하지 못했습니다.",
}


@dataclass
class Reply:
    state: str
    rows: list[dict]
    collected_at: datetime
    http_status: int | None = None
    result_code: str | None = None


def xml_value(node):
    if not len(node):
        return node.text.strip() if node.text else ""
    output = {}
    for child in node:
        name = child.tag.rsplit("}", 1)[-1].lower()
        value = xml_value(child)
        if name in output:
            if not isinstance(output[name], list):
                output[name] = [output[name]]
            output[name].append(value)
        else:
            output[name] = value
    return output


def lower_keys(value):
    if isinstance(value, dict):
        return {key.lower(): lower_keys(item) for key, item in value.items()}
    if isinstance(value, list):
        return [lower_keys(item) for item in value]
    return value


def row_list(value):
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict) and value:
        return [value]
    return []


def parse_reply(response: httpx.Response, stamp: datetime) -> Reply:
    status = response.status_code
    code = ""

    def reply(state, rows=None):
        return Reply(state, rows or [], stamp, status, code if re.fullmatch(r"[0-9]{1,5}", code) else None)

    if status in (401, 403):
        return reply("auth")
    if status == 429:
        return reply("quota")
    if status >= 500 or 300 <= status < 400:
        return reply("upstream")
    if status >= 400:
        return reply("invalid_request")
    try:
        data = response.content.lstrip()
        if data.startswith((b"{", b"[", b"\xef\xbb\xbf{")):
            root = lower_keys(response.json())
        elif data.startswith(b"<") or data.startswith((b"\xff\xfe", b"\xfe\xff", b"\xef\xbb\xbf<")):
            if b"\0" in data or re.search(rb"<!\s*(DOCTYPE|ENTITY)", data, re.I):
                return reply("format")
            root = xml_value(ET.fromstring(data))
        else:
            return reply("format")
    except (ValueError, RecursionError, ET.ParseError):
        return reply("format")
    if not isinstance(root, dict):
        return reply("format")
    root = root.get("response", root)
    if not isinstance(root, dict):
        return reply("format")
    gateway = root.get("openapi_serviceresponse", root)
    header = gateway.get("cmmmsgheader") if isinstance(gateway, dict) else None
    header = header or root.get("header")
    if not isinstance(header, dict):
        return reply("format")
    code = str(header.get("resultcode", header.get("returnreasoncode", ""))).strip()
    if code in {"3", "03"}:
        return reply("empty")
    if code in {"12", "20", "21", "22", "30", "31", "32", "33"}:
        return reply("quota" if code == "22" else "auth")
    if code in {"10", "11"}:
        return reply("invalid_request")
    if code not in {"0", "00", "0000", "200"}:
        return reply("upstream" if code else "format")
    body = root.get("body", root)
    regions = None
    if isinstance(body, dict):
        if "items" not in body and "item" not in body and str(body.get("totalcount", "")) != "0":
            return reply("format")
        items = body.get("items", body if "item" in body else None)
        regions = items.get("item2") if isinstance(items, dict) else None
        if isinstance(items, dict) and "item" in items:
            items = items["item"]
    elif body in ("", None):
        items = None
    else:
        return reply("format")
    rows = row_list(items)
    if regions and len(rows) == 1 and "item2" not in rows[0]:
        rows[0] = {**rows[0], "item2": regions}
    return reply("ok" if rows else "empty", rows)


class CachedHttp:
    def __init__(self, client: httpx.Client):
        self.client = client
        self.cache = {}
        self.locks = [Lock() for _ in range(32)]
        self.guard = Lock()
        # HTTPX INFO 로그에는 쿼리 문자열이 포함됩니다.
        for logger in ("httpx", "httpcore"):
            logging.getLogger(logger).setLevel(logging.WARNING)

    def get(self, url, params, key, *, portal=False, ttl=300):
        if not key:
            return Reply("missing_key", [], datetime.now(KST))
        cache_key = (url, tuple(sorted(params.items())))
        lock = self.locks[hash(cache_key) % len(self.locks)]
        with lock:
            cached = self.cache.get(cache_key)
            if cached and cached[0] > monotonic():
                return cached[1]
            request_params = {**params, ("serviceKey" if portal else "key"): unquote(key) if portal else key}
            try:
                response = self.client.get(url, params=request_params, follow_redirects=False)
                if response.is_redirect and url in (
                    "https://www.nifs.go.kr/OpenAPI_xml", "https://www.nifs.go.kr/OpenAPI_json",
                ):
                    target = urlsplit(urljoin(url, response.headers.get("location", "")))
                    expected = "/api" + urlsplit(url).path
                    if (target.scheme, target.netloc, target.path) == ("https", "www.nifs.go.kr", expected):
                        response = self.client.get(
                            "https://www.nifs.go.kr" + expected, params=request_params, follow_redirects=False,
                        )
                result = parse_reply(response, datetime.now(KST))
            except httpx.TimeoutException:
                result = Reply("timeout", [], datetime.now(KST))
            except httpx.HTTPError:
                result = Reply("upstream", [], datetime.now(KST))
            self.cache[cache_key] = (monotonic() + (ttl if result.state in ("ok", "empty") else 60), result)
            if len(self.cache) > 1024:
                with self.guard:
                    for old in list(self.cache):
                        if old != cache_key and self.cache.get(old, (float("inf"),))[0] <= monotonic():
                            self.cache.pop(old, None)
            return result

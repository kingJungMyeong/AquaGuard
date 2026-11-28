import httpx

from app.data.provider import get_snapshot
from app.marine.service import MarineService
from app.settings import read_settings


def main():
    settings = read_settings()
    with httpx.Client(timeout=httpx.Timeout(4, connect=3), trust_env=False) as client:
        result = MarineService(settings, client).collect(list(get_snapshot().farms), probe=True)
    for status in result.statuses:
        key = "설정됨" if status.keyConfigured else "미설정"
        call = {None: "미호출", True: "성공", False: "실패"}[status.callSucceeded]
        print(f"[{status.id}] {status.name} · 인증키 {key} · 호출 {call}")
        print(f"  수신 {'있음' if status.dataReceived else '없음'} · 항목 {', '.join(status.fields) or '없음'}")
        print(f"  HTTP {status.httpStatuses or []} · 결과 코드 {status.resultCodes or []}")
        latest = status.latestObservedAt or status.latestDate
        print(f"  최신 시각/일자 {latest.isoformat() if latest else '없음'} · {status.message}")


if __name__ == "__main__":
    main()

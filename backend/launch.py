import argparse
import os
import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parent
FRONTEND = BACKEND.parent / "frontend"
HOST = "127.0.0.1"


def free_port(preferred):
    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            server.bind((HOST, preferred))
        except OSError:
            server.bind((HOST, 0))
        return server.getsockname()[1]


def await_ready(client, process, url, accepts):
    for _ in range(45):
        if process.poll() is not None:
            return False
        try:
            response = client.get(url)
            if response.is_success and accepts(response):
                return True
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(.4)
    return False


def main():
    parser = argparse.ArgumentParser(description="AquaGuard 로컬 실행")
    parser.add_argument("--no-browser", action="store_true")
    options = parser.parse_args()
    node = shutil.which("node")
    vite = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
    if not node or not vite.is_file():
        print("Node.js 또는 프런트엔드 의존성이 없습니다. README의 설치 순서를 확인해 주세요.")
        return 1
    processes = []
    try:
        backend_port = free_port(8000)
        web_port = free_port(5173)
        if backend_port == web_port:
            web_port = free_port(5173)
            if backend_port == web_port:
                print("포트를 할당하지 못했습니다. 잠시 후 다시 실행해 주세요.")
                return 1
        backend_url = f"http://{HOST}:{backend_port}"
        web_url = f"http://{HOST}:{web_port}"
        processes.append(subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", HOST, "--port", str(backend_port)],
            cwd=BACKEND))
        with httpx.Client(timeout=2, trust_env=False) as client:
            healthy = lambda response: response.json().get("data", {}).get("status") == "ok"
            if not await_ready(client, processes[-1], backend_url + "/api/health", healthy):
                print("FastAPI가 준비되지 않았습니다. 터미널 오류와 requirements.txt 설치 상태를 확인해 주세요.")
                return 1
            for path, label in (("/api/database/status", "PostgreSQL"), ("/api/agent/status", "Ollama")):
                try:
                    response = client.get(backend_url + path, timeout=12)
                    response.raise_for_status()
                    info = response.json()
                    print(f"{label} 상태 · {info.get('data', info).get('state', 'unknown')}", flush=True)
                except (httpx.HTTPError, ValueError):
                    print(f"{label} 상태 조회 실패 · 대시보드에서 연결을 확인해 주세요.", flush=True)
            processes.append(subprocess.Popen(
                [node, str(vite), "--host", HOST, "--port", str(web_port), "--strictPort"],
                cwd=FRONTEND, env={**os.environ, "AQUAGUARD_API_TARGET": backend_url}))
            if not await_ready(client, processes[-1], web_url + "/api/health", healthy):
                print("Vite 또는 API 프록시가 준비되지 않았습니다. 위 오류와 선택한 포트를 확인해 주세요.")
                return 1
        print(f"AquaGuard 준비 완료 · {web_url}/ · 종료하려면 Ctrl+C", flush=True)
        if not options.no_browser:
            webbrowser.open(web_url + "/")
        while all(process.poll() is None for process in processes):
            time.sleep(.5)
        print("서버가 종료됐습니다. 터미널의 오류를 확인해 주세요.")
        return 1
    except KeyboardInterrupt:
        return 0
    except (OSError, ImportError):
        print("실행 환경 또는 포트 설정을 확인해 주세요.")
        return 1
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())


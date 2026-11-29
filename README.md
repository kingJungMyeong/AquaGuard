# AquaGuard

**해양환경 데이터 기반 AI 양식장 위험 예측 및 대응 에이전트**

스마트 해운물류 × ICT 멘토링 프로젝트입니다. 여러 기관에 흩어진 해양 관측과 어종별 위험 기준을 한 화면에서 확인해, 양식장 주변 해역의 위험 징후와 현장에서 추가로 확인할 사항을 빠르게 파악하는 것을 목표로 합니다. 통영·거제·여수·완도·부산의 시연 지점을 사용합니다.

## 주요 기능

- 지도에서 양식장과 어종을 선택해 수온·염분·조위, 관측소와 관측 시각, 항목별 위험 판단 근거를 확인합니다.
- 관측소의 일평균 수온으로 1~7일 예측과 기간별 MAE·RMSE를 표시합니다. 데이터와 검증 조건이 부족하면 예측을 보류합니다.
- PostgreSQL에서 관측·예측·웹 알림 이력을 조회합니다. 동일 관측과 알림의 중복 저장을 방지합니다.
- 로컬 Ollama 상담에서 실제 호출한 도구와 공식 지침 출처를 확인합니다. DEMO는 가상 데이터, LIVE는 인근 관측소 자료를 사용합니다.

## 기술과 검증 환경

Windows에서 Python 3.13.2, Node.js 20.19.5, npm 10.8.2로 개발·검증했습니다. 프런트엔드는 React·TypeScript·Vite·Tailwind CSS·Leaflet·Recharts, 백엔드는 FastAPI·Uvicorn·SQLAlchemy·Psycopg·PostgreSQL 17·Alembic입니다. 수온 모델은 pandas·scikit-learn을, AI 상담은 Ollama의 `qwen3.5:4b-q4_K_M`를 사용합니다. 재현용 버전은 `backend/requirements.txt`와 `frontend/package-lock.json`에 기록돼 있습니다.

## Windows에서 실행하기

의존성 설치와 환경 설정을 마쳤다면 프로젝트 루트의 `start_aquaguard.bat`를 더블클릭하거나 cmd에서 실행하세요. PostgreSQL과 Ollama의 연결 상태가 터미널에 표시됩니다. 두 서버와 API 프록시가 준비되면 브라우저가 열립니다. 기본 포트가 사용 중이면 대체 주소가 표시됩니다. 이 실행으로 시작한 서버는 실행창에서 Ctrl+C로 종료합니다.

아래 두 터미널 방식은 최초 설치와 개별 서버 실행에도 사용할 수 있습니다. [최종 개발 보고서](docs/FINAL_DEVELOPMENT_REPORT.md)

Python 3.13, Node.js 20.19 이상(20 계열) 또는 22.12 이상, npm이 필요합니다. VS Code에서 `aquaguard` 폴더를 열고 **명령 프롬프트(cmd)** 터미널 두 개를 사용합니다.

### 터미널 1 · FastAPI

```cmd
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
if not exist .env copy .env.example .env
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

처음에는 `DATA_MODE=demo`, `DB_ENABLED=false` 설정으로 시작할 수 있습니다. 기존 `.env`가 있으면 복사 명령에서 건너뜁니다. 가상환경 생성과 설치는 처음 실행하거나 의존성이 변경될 때 수행합니다. [Swagger API 문서](http://127.0.0.1:8000/docs) · [서버 상태 확인](http://127.0.0.1:8000/api/health)

### 터미널 2 · 웹 대시보드

프로젝트 루트의 새 터미널에서 실행합니다.

```cmd
cd frontend
npm ci
npm run dev
```

Vite가 준비되면 브라우저에서 대시보드를 엽니다. Vite는 `/api` 요청을 `127.0.0.1:8000`으로 전달합니다. 연결 오류가 표시되면 첫 번째 터미널에서 Uvicorn 실행 상태를 확인한 뒤 화면에서 **다시 시도**를 누릅니다. 각 서버를 종료하려면 해당 터미널에서 Ctrl+C를 누릅니다. [대시보드](http://127.0.0.1:5173/)

## 공공데이터 연결과 모드 전환

1. `backend/.env`를 열고 승인된 API의 변수에서 `=` 뒤에 해당 이용 키를 붙여 넣습니다. 공공데이터포털은 일반 인증키(Decoding)를 권장하고, 국립수산과학원은 각 서비스에서 발급한 키를 입력합니다. 승인 전인 항목은 비워 둡니다. 이 파일은 Git에서 제외됩니다.
2. 기존 가상환경에 새 의존성을 설치한 뒤 아래 진단을 실행합니다. 진단은 서버 실행 여부와 현재 모드에 상관없이 설정된 키가 있는 기관에만 요청을 보냅니다. 키 설정 여부, 호출 결과, 수신 항목, 최신 수신 시각·일자, 오류 분류를 출력합니다.
3. `DATA_MODE=live`로 저장하고 Uvicorn을 종료한 뒤 다시 실행합니다. 브라우저에서 새로고침하면 **LIVE - 공공데이터 모드**와 기관별 상태가 보입니다. `DATA_MODE=demo`로 되돌리고 Uvicorn을 재시작하면 기존 가상 데이터가 표시됩니다.

```cmd
cd backend
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -X utf8 -m app.marine.diagnose
```

환경변수 이름은 [설정 예시](backend/.env.example)에 있습니다. 실제 모드의 **공공데이터 API 연결 상태**를 펼치거나 [연결 상태 API](http://127.0.0.1:8000/api/sources)를 확인할 수 있습니다.

| 설정 | 발급처 |
|---|---|
| `KHOA_API_KEY` | [국립해양조사원 조위관측](https://www.data.go.kr/data/15155508/openapi.do) |
| `MOF_API_KEY` | [해양수산부 해양수질자동측정망](https://www.data.go.kr/data/15127779/openapi.do) |
| `NIFS_COASTAL_API_KEY` · `NIFS_REALTIME_API_KEY` · `NIFS_REDTIDE_API_KEY` · `NIFS_FISHERY_API_KEY` | [국립수산과학원 OpenAPI](https://www.nifs.go.kr/openApi/actionOpenapiInfoList.do)의 연안정지·실시간·적조·어장환경 |

### 실제 모드에서 표시하는 자료

- 기존 양식장 좌표는 시연용입니다. 인근 공식 관측소 자료를 연결하며 직선거리 35 km 범위에서 최신 유효값을 표시합니다. 2시간이 지난 실시간 자료는 화면에 오래된 자료로 표시합니다. 거리와 신선도는 AquaGuard 표시 기준입니다.
- 조회 결과와 수집 시각은 프로세스 메모리에 캐시합니다. 화면 새로고침은 백엔드에 재조회하며 캐시 유효 시간 내에는 기관에 같은 요청을 반복하지 않습니다.
- 공개 가이드에 좌표와 단위가 없는 해양수산부 자료는 연결 진단에서 수신 여부를 확인할 수 있습니다. 양식장별 용존산소 표시에는 정점 코드와 공식 좌표의 대응표 및 필드 단위가 필요합니다.
- 적조 속보는 별도 참고 자료이며 양식장별 발생 여부는 확인 불가로 표시합니다. 정기조사 자료는 실시간 카드와 분리합니다. 위험과 예측의 미확인 항목은 판단 보류로 표시합니다. 상담은 인근 관측소 자료와 공식 지침을 도구로 조회합니다.

## 실제 연결 검증 및 수온 이력

최종 LIVE 검증에서 다섯 시연 지점 인근 관측소의 수온·염분·조위를 확인했습니다. 용존산소는 최신 매칭 자료가 확보될 때까지 자료 없음으로, 적조는 적용 해역과 상태가 확인될 때까지 확인 불가로 표시합니다.

수집한 일별 수온 이력은 로컬 SQLite `backend/data/temperature.sqlite3`에 있습니다. `daily_temperature`는 출처·관측소 코드·한국 시각 기준 날짜를 기본 키로 사용하고, 수온·표본 수·마지막 관측 시각·수집 시각을 저장합니다. 조위관측소 수온은 시간 간격 60분 요청에서 확인한 값의 일평균입니다. 연안정지 관측은 해당 날짜의 원 관측값입니다. 누락일에는 값을 보간하지 않습니다. SQLite 파일은 Git에서 제외됩니다.

```cmd
cd backend
.venv\Scripts\python.exe -X utf8 -m app.marine.history --days 30
```

30~90일을 지정할 수 있습니다. 조위관측소에서 이미 저장한 날짜는 다시 요청하지 않습니다. `--source khoa` 또는 `--source coastal`로 한 공급처만 조회할 수 있습니다. 자동 테스트는 실제 키와 LIVE 설정을 격리합니다.

## 어종별 위험도와 검증된 수온 모델

LIVE 화면은 우럭·광어·참돔·굴의 공식 자료에 수록된 수온 기준을 인근 관측소에 적용해 참고 판정을 표시합니다. 어종을 바꾸면 선택 양식장과 지도 마커의 등급이 갱신됩니다. 알림 목록은 등록 어종의 현재 관측에서 생성하며, 위험 근거에는 적용 출처와 미확인 항목을 표시합니다. 용존산소와 적조의 현재 적용 여부처럼 자료가 부족한 항목은 보류합니다.

5개 조위관측소의 일평균으로 최근값 유지·이동평균·선형회귀 추세를 비교합니다. 시간순 검증을 통과한 기간만 미래 예측을 표시합니다. **데이터 분석**에서 양식장을 선택하면 기간별 MAE·RMSE, 표본 수와 참고 범위를 볼 수 있습니다. 이번 독립 검증에서 전체 오차는 최근값 유지가 더 낮았습니다.

- [위험 기준과 적용 조건](docs/RISK_REFERENCES.md)
- [모델 방법과 실제 점수](docs/MODEL_REPORT.md)

## 로컬 AI 상담

처음 설정할 때는 Windows용 Ollama를 설치하고 cmd에서 `ollama pull qwen3.5:4b-q4_K_M`를 실행합니다. `ollama list`로 모델 설치 여부를 확인합니다. 백그라운드 앱이 실행 중이면 그 서버를 사용하며, 꺼져 있으면 별도 터미널에서 `ollama serve`를 실행합니다. [Windows 설치 가이드](https://docs.ollama.com/windows) · [모델 페이지](https://ollama.com/library/qwen3.5:4b-q4_K_M) · [연결 상태 API](http://127.0.0.1:8000/api/agent/status)

`backend/.env`의 상담 설정은 `LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://127.0.0.1:11434`, `OLLAMA_MODEL=qwen3.5:4b-q4_K_M`, `OLLAMA_NUM_CTX=4096`, `AI_AGENT_ENABLED=true`입니다. 설정 변경 후 FastAPI를 다시 시작합니다.

V2의 LIVE 상담은 FastAPI에서 LangGraph를 실행하고 LangChain ChatOllama로 도구를 선택합니다. 응답 아래에서 그래프 실행 단계, 추가 조회, 도구 성공·실패 및 출처를 펼칠 수 있습니다. 연결 문제가 생겼을 때는 규칙 기반 모드와 대체 조회가 표시됩니다. 이전 질문 최대 3개를 문맥으로 활용하며, 메뉴 이동 후에도 현재 탭의 대화는 유지됩니다. 상담 헤더에서 초기화할 수 있습니다. 기존 환경을 업데이트할 때는 백엔드 가상환경에서 `python -m pip install -r requirements.txt`를 실행하고 서버를 다시 시작합니다. [실행 구조](docs/LANGGRAPH_ARCHITECTURE.md) · [LIVE 비교 결과](docs/AGENT_BENCHMARK_REPORT.md)

LIVE 상담을 재현하려면 `backend/.env`에서 `DATA_MODE=live`와 위 Ollama 설정을 적용하고 `start_aquaguard.bat`를 실행합니다. AI 상담에서 현재 환경·7일 수온 전망·대응 추천 질문을 선택한 뒤 **에이전트 실행 단계**와 **실제 모델 도구 호출**을 펼칩니다. `POST /api/chat`의 `data.execution.steps`에 같은 단계가 순서대로 반환됩니다. [그래프 SVG](docs/agent-verification/langgraph-v2.svg) · [보고서용 PNG](docs/agent-verification/langgraph-v2.png)

## PostgreSQL 저장소

PostgreSQL 17을 설치한 뒤 pgAdmin 등에서 AquaGuard 전용 로그인 역할과 그 역할이 소유하는 데이터베이스를 만듭니다. 애플리케이션에는 해당 전용 계정을 사용합니다. `backend/.env`에서 `DB_ENABLED=true`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`를 설정합니다. 로컬 기본값은 호스트 `127.0.0.1`, 포트 `5432`입니다. 비밀번호는 실제 `.env`에만 입력합니다. [PostgreSQL 설치 안내](https://www.postgresql.org/download/windows/)

VS Code의 cmd 터미널에서 프로젝트 루트를 연 뒤 실행합니다. 마이그레이션은 최초 설정 또는 스키마 변경 시 적용합니다. 이전 명령은 기존 자료를 보존하며 같은 데이터를 반복 입력해도 중복되지 않습니다.

```cmd
cd backend
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m app.database.import_data
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

브라우저의 **데이터 분석**에서 연결과 저장 건수, 선택 양식장의 수온·알림·예측 이력을 확인합니다. 일별 수온은 최근 90일 이내 가까운 관측소의 최신 30건을 표시합니다. LIVE 요청 시 외부 관측 수집 캐시를 재사용합니다. 공급처 연결 실패 시 복원한 기존 관측값에는 저장 자료와 오래된 자료 표시가 붙습니다. DB 자체의 저장·조회 장애는 연결 상태에 표시되며 기존 공공데이터 조회는 계속됩니다. [데이터베이스 상태](http://127.0.0.1:8000/api/database/status) · [데이터베이스 보고서](docs/DATABASE_REPORT.md)

## 검증 명령

`backend`에서 `.venv\Scripts\python.exe -m pytest -q`로 API와 위험도 자동 테스트를 실행합니다. `frontend`에서 `npm run typecheck`로 타입을 검사하고 `npm run build`로 `dist/`를 생성합니다. FastAPI가 실행 중이면 `npm run preview`로 운영 빌드를 확인할 수 있습니다. [운영 빌드 미리보기](http://127.0.0.1:4173/)

## 검증 성과와 한계

2026년 11월 29일 최종 검증에서 공급처 6곳의 응답, 실제 관측 1,598건·일별 수온 502건·예측 35건·웹 알림 8건을 확인했습니다. pytest 82개, TypeScript와 Vite 빌드가 통과했습니다. 실제 Ollama는 정상 질문 9개에서 도구를 호출했고 미등록 지점 질문 1개는 입력 단계에서 안내했습니다. 개발 당시의 스냅샷 건수는 새 수집에 따라 달라집니다. [테스트 보고서](docs/TEST_REPORT.md)

최신 인근 용존산소, 양식장에 적용되는 적조 특보 해역, 새로운 독립 일평균 기간의 모델 성능은 추가 확인이 필요합니다. 현장 센서, 양식장 등록·수정, 외부 알림과 클라우드 배포는 구현 범위 밖입니다. 후속 개선은 공식 정점 좌표·단위 확보와 적조 특보의 시공간 검증, 계절별 예측 검증에 우선순위를 둡니다.

## 데이터와 기능

- 양식장·어종 선택, 지도, 해양환경 카드, 관측·예시 예측 그래프, 알림, 상담을 서버에서 받은 DEMO 데이터로 표시합니다.
- 백엔드 데이터 파일은 `backend/app/data/demo.json`입니다. 데이터 공급, Pydantic 모델, API 라우터, 위험 판정과 상담 서비스를 분리했습니다. 프런트엔드는 `frontend/src/api/`를 통해 API를 호출합니다.
- 정상 응답의 `meta`에는 출처, 테스트 여부, 샘플 관측 시각, 신선도 비교 기준 시각, 누락 항목과 데이터 상태가 들어 있습니다. 위험도 조회에서 `species`를 생략하면 양식장 기본 어종을 사용합니다.
- 샘플 시각은 시연을 위해 고정합니다. 6시간 신선도는 샘플 기준 시각과 비교합니다. 새로고침은 서버에서 데이터를 다시 받고 샘플 관측 시각을 그대로 표시합니다.
- DEMO의 위험 기준과 예측값은 시연용입니다. LIVE는 검증된 수온 기준과 관측소 기반 예측을 표시하고 데이터베이스가 활성화되면 실측·분석 이력을 저장합니다.
- Leaflet 지도는 로컬 GeoJSON을 사용합니다. 지도 경계는 Natural Earth 공개 데이터에서 남해안 영역을 추렸습니다. [Natural Earth 육지 데이터](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-land/)

## 문서

- [작업 지침](AGENTS.md)
- [프로젝트 명세](docs/PROJECT_SPEC.md)
- [개발 계획](docs/DEVELOPMENT_PLAN.md)
- [개발 기록](docs/DEVELOPMENT_LOG.md)
- [테스트 보고서](docs/TEST_REPORT.md)
- [제출용 요약](docs/SUBMISSION_SUMMARY.md)
- [영상 시연 대본](docs/DEMO_SCRIPT.md)
- [데이터 출처와 재배포 범위](docs/SUBMISSION_SUMMARY.md#데이터-출처와-재배포-범위)

개요서 원본은 `docs/`에 보관합니다. 파일명에 개인 식별 정보가 포함되어 Git 추적에서 제외합니다.

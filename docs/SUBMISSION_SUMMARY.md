# AquaGuard 제출용 결과 요약

## V2 후속 자료

코드의 V2 브랜치에는 LangGraph 실행 경로, LangChain ChatOllama, 근거 검증·추가 조회 및 상담 UI가 포함됩니다. 보고서나 시연 자료를 갱신할 때 실제 실행 경로, 복합 질문의 도구별 결과, 용존산소·적조 한계, V1/V2 응답 시간 비교를 포함할 수 있습니다. 아래 본문의 수치와 시연 자료는 기존 완성본의 기록입니다. [V2 고도화 보고서](AGENT_UPGRADE_REPORT.md) · [실측 증빙](AGENT_BENCHMARK_REPORT.md)

- 국문명 · 해양환경 데이터 기반 AI 양식장 위험 예측 및 대응 에이전트
- 영문명 · AquaGuard — AI Agent for Aquaculture Risk Forecasting and Response Using Marine Environmental Data
- 검증 기준일 · 2026년 11월 29일 KST
- 프로젝트 유형 · 스마트 해운물류 × ICT 멘토링

## 개발 목적과 기능

여러 기관이 제공하는 관측값과 어종별 위험 근거를 한 화면에서 확인하고, 양식장 운영자가 현장에서 추가 확인할 항목을 파악하도록 지원합니다. 통영·거제·여수·완도·부산의 시연 위치, 우럭·광어·참돔·굴을 대상으로 지도, 관측 환경, 위험도, 1~7일 수온 예측, 웹 알림, AI 상담 및 저장 이력을 제공합니다. 입력 자료의 출처·시각·신선도와 판단 보류 항목을 화면에 표시합니다. 실제 피해 감소나 운영 효율 향상은 측정하지 않았습니다. [프로젝트 명세](PROJECT_SPEC.md) · [최종 개발 보고서](FINAL_DEVELOPMENT_REPORT.md)

## 개발 환경과 버전

개발 기록의 PC 사양은 Windows, AMD Ryzen 7 7840HS, DDR5 16GB, NVIDIA RTX 4050 Laptop GPU(VRAM 6GB)입니다. 로컬 모델 시험에서 `ollama ps`는 모델 적재 약 3.1GB, GPU 100%, 문맥 4096을 표시했습니다. 응답 시간은 해당 환경의 실측 사례입니다.

| 구분 | 버전 |
|---|---|
| 도구 | Python 3.13.2, Node.js 20.19.5, npm 10.8.2, Git 2.53.0.windows.2 |
| 웹 | React 19.3.1, TypeScript 5.9.3, Vite 7.3.8, Tailwind CSS 4.3.5 |
| 지도·시각화 | Leaflet 1.9.4, React Leaflet 5.0.0, Recharts 3.11.2, Lucide React 0.468.0 |
| 서버·DB | FastAPI 0.164.0, Uvicorn 0.55.0, HTTPX 0.29.0, PostgreSQL 17, SQLAlchemy 2.0.58, Psycopg 3.3.9, Alembic 1.20.1 |
| 모델·테스트 | pandas 3.1.1, NumPy 2.5.5, scikit-learn 1.9.1, pytest 9.2.0 |
| 로컬 상담 | Ollama CLI 0.40.19, `qwen3.5:4b-q4_K_M`, 문맥 4096 |

런타임과 검증 버전은 작업 기록을, 파이썬 패키지는 `backend/requirements.txt`, 웹 패키지는 `frontend/package-lock.json`을 기준으로 표기했습니다. Ollama CLI 버전은 제출 준비 시 다시 확인했습니다.

## 공공데이터 API 6개

| 기관·서비스 | 최종 검증 결과 | 공식 출처 |
|---|---|---|
| 국립해양조사원 조위관측소 최신 관측데이터 | 수온·염분·조위·관측 시각 | [공공데이터포털](https://www.data.go.kr/data/15155508/openapi.do) |
| 해양수산부 실시간 해양수질자동측정망 | 용존산소 필드는 수신했으나 2020년 표본이며 공식 좌표·단위와 최신 인근 매칭을 확정하지 못함 | [공공데이터포털](https://www.data.go.kr/data/15127779/openapi.do) |
| 국립수산과학원 연안정지관측정보 | 수온·관측일·QC 필드 수신 | [기관 API 목록](https://www.nifs.go.kr/openApi/actionOpenapiInfoList.do) |
| 국립수산과학원 실시간 해양수산환경 관측시스템 | 수온·정점·관측 시각 수신 | [기관 API 목록](https://www.nifs.go.kr/openApi/actionOpenapiInfoList.do) |
| 국립수산과학원 적조정보 | 14일 조회가 정상 빈 응답으로 반환 | [기관 API 목록](https://www.nifs.go.kr/openApi/actionOpenapiInfoList.do) · [적조속보](https://www.nifs.go.kr/board/actionBoard0023List.do) |
| 국립수산과학원 어장환경관측자료 | 93일 조회가 정상 빈 응답으로 반환 | [기관 API 목록](https://www.nifs.go.kr/openApi/actionOpenapiInfoList.do) |

최종 검증에서 6개 조회의 HTTP 상태는 200, 기관 결과 코드는 `00`이었습니다. 이는 해당 요청이 처리됐다는 결과입니다. 적조의 현재 적용 여부는 확인 불가입니다. 발표 시점에는 화면에 표시된 각 자료의 실제 관측 시각을 읽습니다. [실제 연결 상세](FINAL_DEVELOPMENT_REPORT.md)

## 자료 수집, 저장 건수 및 DB 구조

다음 수치는 8단계의 LIVE 점검 당시 스냅샷입니다. 후속 관측과 어종 변경에 따라 이력은 늘어날 수 있습니다. DB 테이블 14개는 Alembic `0001`, `0002`로 구성했습니다.

| 테이블 | 업무 구조와 중복 방지 | 건수 |
|---|---|---:|
| `farms` | 시연 지점 ID·좌표·기본 어종, 어종 FK | 5 |
| `species` | 어종 이름 | 4 |
| `monitoring_stations` | 공급 목록·정점 코드 복합키, 좌표 | 48 |
| `marine_observations` | 출처·정점·항목·관측 시각·수심·종류로 중복 식별 | 1,598 |
| `marine_source_status` | 공급처별 최신 수집 상태와 필드 | 6 |
| `redtide_records` | 출처·속보 코드·보고일 | 0 |
| `species_thresholds` | 어종 FK, 기준·적용 조건·공식 출처 | 11 |
| `risk_assessments` | 양식장·어종·판정 지문, 근거 및 미확인 항목 | 15 |
| `temperature_history` | 출처·정점·KST 날짜, 온도·표본 수 | 502 |
| `model_runs` | 정점 FK, 모델·학습 범위·평가 메타데이터 | 5 |
| `temperature_forecasts` | 실행 FK와 예측 날짜 | 35 |
| `model_metrics` | 실행 FK·모델·기간별 MAE·RMSE·표본 | 105 |
| `alerts` | 고유 알림 ID, 양식장·발생 시각 | 8 |
| `knowledge_documents` | 문서 ID, 지침·출처·적용 조건 | 9 |

502개 일별 수온 중 조위관측소 5곳의 450개 일평균을 예측에 사용했고, 연안정지 수온 52개는 별도 자료로 보관했습니다. 동일 관측·알림 재삽입 시 0행 증가를 확인했습니다. 새 FastAPI 프로세스가 거제 수온 30건, 알림 2건, 예측 실행 1건을 동일하게 읽었습니다. [DB 구축 보고서](DATABASE_REPORT.md)

## 어종별 위험도

최신 관측소 수온을 어종별 적정 범위와 생리 참고 한계에 비교합니다. 적정 범위를 벗어나면 주의, 참고 한계에 도달하면 위험 후보로 표시합니다. 우럭·광어·참돔의 수온은 수과원 기후변화 평가 백서 표 3-3-1, 굴은 수과원 주요 양식생물 적정 사육 수온 표를 사용했습니다. 어종별 생육 범위, 양식 조건, 적조 특보를 구분합니다. 용존산소·염분·급변 또는 특보 적용 여부의 근거가 불충분하면 부분 분석과 판단 보류를 표시합니다. 인근 정점 관측이므로 현장 수심과 탱크 상태는 직접 확인해야 합니다. [기준·적용 조건](RISK_REFERENCES.md) · [수과원 백서](https://www.nifs.go.kr/cmmn/file/climatechange_03.pdf) · [굴 자료](https://www.nifs.go.kr/news/actionNewsView.do?MENU_ID=M0000307&NEWS_SEQ=1093)

## 수온 예측 모델과 성능

2026년 8월 31일~11월 28일의 관측소당 90개 일평균을 이용했습니다. 시간순 교정과 독립 검증을 분리하고 각 예측 원점까지 관측된 수온만 입력했습니다. 누락을 미래값으로 채우지 않습니다. 표는 5개 정점, 1~7일 독립 검증을 집계한 값입니다.

| 모델 | 방법 | MAE °C | RMSE °C |
|---|---|---:|---:|
| 최근값 유지 | 마지막 관측값 사용 | 0.644 | 0.877 |
| 7일 이동평균 | 최근 유효 값 평균 | 1.009 | 1.191 |
| 14일 선형회귀 | 최근 유효 값의 추세 | 0.733 | 0.881 |

5곳 모두 교정 구간에서 선형회귀가 선택됐고 독립 검증의 공개 조건을 충족해 기준일 11월 28일의 1~7일 결과를 저장했습니다. 독립 검증 전체는 최근값 유지가 더 강했고, 7일차 MAE는 선형회귀 0.955°C, 최근값 유지 1.037°C였습니다. 새로운 계절과 미래 관측에서 다시 비교해야 합니다. [모델별·예측 기간별 결과](MODEL_REPORT.md)

## AI 에이전트와 RAG

FastAPI가 실제 관측·위험도·수온 예측·적조·위험 알림·양식장 목록과 비교·지식 검색 도구 8개를 Ollama에 제공합니다. 허용 도구와 인자를 검증하고 모델이 고른 도구만 호출합니다. 수치·등급·출처는 서버가 검증된 결과로 표시합니다. 9개 지식 문서는 네 어종의 관리, 고수온·저수온·저산소·적조 대응, 현장 점검을 다룹니다. 기관·자료 제목·URL·적용 조건을 포함한 키워드 검색을 사용합니다.

| 실제 질문 | 호출 도구 및 응답 | 시간 |
|---|---|---:|
| 통영 위험도와 판단 근거 | `analyze_farm_risk`, 우럭 기준 판단 보류, 통영 영운 14.6°C | 1.65초 |
| 거제는 왜 주의인가요? | `analyze_farm_risk`, 거제 가배 13.6°C와 넙치 적정 하한 20°C 비교 | 1.46초 |
| 통영과 거제 수온 비교 | `get_farm_environment` 두 건과 `compare_farms`, 14.6°C와 13.6°C | 3.16초 |
| 앞으로 일주일 수온 | `get_temperature_forecast`, 통영 일평균 예측 13.94°C부터 7일차 12.21°C까지 | 1.52초 |
| 저수온 시 어떤 점을 확인하나요? | `search_aquaculture_guidelines`, 현장 수온·수심·섭이·유영 확인과 수과원 백서 출처 | 2.00초 |
| 그곳의 수온은 몇 도인가요? | `get_farm_environment`, 직전 질문의 거제 양식장으로 문맥 해석 | 1.70초 |

정상 질의 9개에서 실제 도구를 호출했고, 미등록 지점 1개는 입력 검증 안내를 표시했습니다. 연결 장애 시 규칙 기반 모드가 표시됐습니다. [AI 에이전트 보고서](AI_AGENT_REPORT.md) · [Ollama 도구 호출](https://docs.ollama.com/capabilities/tool-calling)

## 검증과 문제 해결

- pytest **82개 통과**, TypeScript와 Vite 프로덕션 빌드 성공. Edge 1440px 데스크톱과 390px 에뮬레이션에서 메뉴, 지도, 알림, 새로고침, API 장애 복구를 확인했습니다.
- 초기 PostgreSQL 중복 검사는 드라이버의 행 수 대신 SQL `RETURNING`과 실제 테이블 건수를 사용해 확인했습니다. 테스트용 포트로 DB·Ollama 연결 실패를 재현했습니다.
- 저수온 질문 표현이 지침 검색으로 이어지지 않아 의도 판별을 보완했고, 실제 모델과 회귀 테스트로 재확인했습니다.
- Windows 배치 파일의 줄바꿈을 CRLF로 정리했습니다. 기본 포트 점유 시 대체 포트에서 백엔드·Vite 프록시를 확인했습니다. 자동 브라우저 호출은 시험에서 생략하고 Edge를 별도로 검증했습니다.
- Codex는 사용자 요구를 단계별 구현 작업으로 나눠 저장소 코드와 문서를 편집하고, 환경·데이터 검증 명령을 실행해 결과를 기록했습니다. 사용자 제공 PC 사양과 키 설정을 바탕으로 로컬 통합을 시험했고, API 응답과 확인하지 못한 항목을 구분했습니다. [개발 일지](DEVELOPMENT_LOG.md) · [테스트 보고서](TEST_REPORT.md)

## 데이터 출처와 재배포 범위

| 저장소 자료 | 출처 및 공개 범위 |
|---|---|
| `backend/app/data/demo.json` | 프로젝트의 고정 가상 시연 자료입니다. 실제 양식장과 관측 자료로 표시하지 않습니다. |
| `frontend/public/south-coast.geojson` | Natural Earth 1:10m 육지 데이터에서 남해안 영역을 추렸습니다. 원본은 퍼블릭 도메인입니다. [원본](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-land/) · [이용 조건](https://www.naturalearthdata.com/about/terms-of-use/) |
| `backend/app/marine/stations.json` | 조위관측소 운영 현황에서 추린 코드·좌표입니다. 공식 파일 데이터의 이용허락범위는 제한 없음이며 출처 URL을 유지합니다. [국립해양조사원 운영 현황](https://www.data.go.kr/data/15146602/fileData.do) |
| 위험 기준·지식 베이스 JSON | 공식 출처·참고 수치와 프로젝트가 작성한 요약을 제공합니다. 공식 보고서·매뉴얼의 원문 PDF와 이미지 전체는 배포 대상에서 제외합니다. [기준 출처](RISK_REFERENCES.md) · [지식 베이스 설명](AI_AGENT_REPORT.md) |
| API 원응답·일별 SQLite·DB 덤프 | 공개 후보 및 제출 ZIP에서 제외합니다. 국립해양조사원 조위 API는 공공누리 제1유형, 해양수산부 측정망 API는 포털에 이용허락범위 제한 없음으로 표시됩니다. 수과원 API 원자료에 대한 포괄적인 재배포 허가는 목록 페이지에서 확인되지 않았습니다. [조위 API](https://www.data.go.kr/data/15155508/openapi.do) · [수질 API](https://www.data.go.kr/data/15127779/openapi.do) · [수과원 API 목록](https://www.nifs.go.kr/openApi/actionOpenapiInfoList.do) |

프로젝트 자체 코드의 공개 라이선스는 지정되어 있지 않습니다. 원자료 이용 조건과 코드의 재사용 허락은 별개입니다. Ollama 모델 파일은 사용하는 PC에서 공식 배포본을 받습니다. [Ollama Windows](https://docs.ollama.com/windows) · [공식 모델](https://ollama.com/library/qwen3.5:4b-q4_K_M)

## 제한과 후속 방향

최신 인근 용존산소와 적조 특보 적용 해역, 신규 독립 기간의 수온 모델, 모바일 실기기·장기 부하와 운영 DB 재시작은 추가 검증 대상입니다. 현장 센서, 양식장 등록·수정, 문자·카카오톡·이메일, 외부 배포는 미구현입니다. 공식 정점 좌표·측정 단위를 확보하고, 적조 특보를 시각·해역과 연결한 뒤 계절과 기간별 예측 적합성을 별도로 재검증할 수 있습니다. [실행 방법](../README.md) · [시연 영상 대본](DEMO_SCRIPT.md)


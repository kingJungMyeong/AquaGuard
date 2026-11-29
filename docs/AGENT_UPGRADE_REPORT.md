# AquaGuard V2 에이전트 고도화 보고서

복구 지점은 기존 `main`의 `6ab15a7`이며 로컬 `v1-recovery` 태그로 보존했습니다. `feature/langgraph-agent-v2`에서 작업했고 원본 제출물, 환경 설정, PostgreSQL 스키마와 기존 데이터를 보존했습니다.

| 항목 | V1 | V2 |
| --- | --- | --- |
| 실행 구조 | Python 반복문과 직접 Ollama HTTP 요청 | LangGraph 노드와 조건부 전이, LangChain ChatOllama |
| 증거 확인 | 지점과 필수 도구, 블록 순서 검증 | V1 확인에 관측 시각·출처·중복 수치 검증 및 자료 제약 기록 추가 |
| 복합 질문 | 질문 의도별 도구 후보와 추가 라운드 | 현재 환경과 예측·지침, 용존산소와 적조의 개별 근거 확인 |
| 양식장 비교 | 양식장별 등록 어종의 위험도 | 위치별 4개 지원 어종 위험도 |
| 데이터베이스 | 상담 도구에서 위험·예측·알림 저장 경로도 호출 | 상담 도구는 읽기 전용 경로, 모니터링 API의 저장 경로 유지 |
| 상담 UI | 답변, 출처, 도구 목록 및 시간 | 실제 그래프 단계, 재조회 횟수, 도구별 상태, 대체 조회, 모델 정보 및 넓은 답변 영역 |

Python 3.13.2, FastAPI 0.164.0, Pydantic 2.14.4에 LangChain 1.2.0, LangGraph 1.0.5, langchain-core 1.2.7, langchain-ollama 1.0.1을 설치했습니다. langchain-core의 제약 때문에 packaging을 26.4에서 25.0으로 조정했습니다. 전체 고정 버전은 `backend/requirements.txt`에 있습니다. 로컬 `qwen3.5:4b-q4_K_M`에서 함수 호출과 JSON 구조 응답을 각각 검증했습니다.

## 기존 소스와 문서 비교

- V1도 이미 실제 도구 호출, Pydantic 검증, 복수 도구, 최근 질문 문맥 및 규칙 대체 경로를 갖추고 있었습니다. V1 문서의 조회 도구 설명은 모델에 노출한 인터페이스와 일치하지만, 실제 위험도·예측·알림 도구는 모니터링 API의 저장 함수를 재사용했습니다. V2에서 상담 측 저장 경로를 제거했습니다.
- 기존 AI 보고서의 78개 테스트 수는 6단계 당시 기록입니다. V1 최신 커밋에서 다시 실행한 결과는 82개입니다.
- `backend/app/marine/prediction.py`는 `sklearn.linear_model.LinearRegression`을 가져와 최근 14일의 유효 수온과 일자 인덱스로 `fit`하고, 7일 인덱스에 `predict`를 호출합니다. MAE는 NumPy의 절대 오차 평균이고 RMSE는 제곱 오차 평균의 제곱근입니다. scikit-learn은 회귀 학습·예측에 사용합니다.
- 구현 줄 번호는 [LinearRegression 가져오기](../backend/app/marine/prediction.py#L6), [학습 fit](../backend/app/marine/prediction.py#L26), [7일 예측 predict](../backend/app/marine/prediction.py#L30), [NumPy MAE·RMSE](../backend/app/marine/prediction.py#L76-L77)입니다.
- PostgreSQL 상담 조회는 수온 이력과 위험 알림 이력을 사용합니다. 실시간 공공 API 응답과 이력·저장 대체 관측의 시각을 표시합니다. 공식 적조 특보의 유효 시각·공간 적용 조건을 확인할 수 없는 위치에는 확인 불가를 표시합니다.

## 적용 범위

브라우저는 상담 응답 완료 후 검증 단계와 도구 결과를 표시합니다. 모델은 공식 지침과 관측 근거의 배열을 선택합니다. 시계열 외부 변화나 다른 시각·관측소의 차이는 동일 관측의 충돌로 간주하지 않습니다. 모델 출력에서 수치·위험 등급을 직접 채택하지 않습니다. 어종 기준과 모델 공개 조건은 기존 분석을 사용하며, 반드시 현장 자료와 함께 해석해야 합니다.

## 변경 파일

| 범위 | 파일 |
| --- | --- |
| 그래프 및 모델 연결 | `backend/app/agent/service.py`, `backend/app/agent/ollama.py`, `backend/app/agent/langchain_ollama.py` (추가) |
| 도구와 API | `backend/app/agent/tools.py`, `backend/app/marine/integration.py`, `backend/app/models/monitoring.py`, `backend/app/routers/monitoring.py` |
| 의존성 및 회귀 테스트 | `backend/requirements.txt`, `backend/tests/test_agent.py` |
| 상담 화면 | `frontend/src/App.tsx`, `frontend/src/components/Consultation.tsx`, `frontend/src/data/types.ts`, `frontend/src/styles.css` |
| 공개 설정과 기존 문서 | `.gitignore`, `README.md`, `docs/AI_AGENT_REPORT.md`, `docs/DEVELOPMENT_LOG.md`, `docs/TEST_REPORT.md`, `docs/FINAL_DEVELOPMENT_REPORT.md`, `docs/SUBMISSION_SUMMARY.md`, `docs/DEMO_SCRIPT.md` |
| 추가 문서와 증빙 | `docs/LANGGRAPH_ARCHITECTURE.md`, `docs/AGENT_UPGRADE_REPORT.md`, `docs/AGENT_BENCHMARK_REPORT.md`, `docs/agent-verification/` |

[실행 구조](LANGGRAPH_ARCHITECTURE.md) · [측정 결과](AGENT_BENCHMARK_REPORT.md)

# AquaGuard V2 상담 실행 구조

LIVE 모드에서 Ollama 상담이 활성화되면 FastAPI의 `POST /api/chat`가 컴파일된 LangGraph를 실행합니다. 도구 선택은 LangChain의 `ChatOllama.bind_tools`를 사용합니다. 답변 구성은 `with_structured_output`의 JSON 스키마로 검증합니다. DEMO 상담과 LIVE에서 상담 기능을 끈 경우의 규칙 요약도 같은 API에서 제공됩니다.

다음 구조는 `GRAPH.get_graph().draw_mermaid()`에서 추출했습니다. 점선은 조건부 전이입니다.

보고서용 이미지는 컴파일된 `GRAPH.get_graph()`의 8개 노드와 12개 전이를 사용합니다. [SVG](agent-verification/langgraph-v2.svg) · [3300 × 2460 PNG](agent-verification/langgraph-v2.png)

```mermaid
graph TD;
    __start__([__start__])
    __end__([__end__])
    __start__ --> analyze;
    analyze -.-> recover;
    analyze -.-> select_tools;
    compose -.-> __end__;
    compose -.-> recover;
    execute_tools --> verify_evidence;
    select_tools -.-> execute_tools;
    select_tools -.-> recover;
    verify_evidence -.-> compose;
    verify_evidence -.-> recover;
    verify_evidence -.-> select_tools;
    recover --> __end__;
```

| 노드 | 입출력 및 판단 |
| --- | --- |
| `analyze` | 질문과 직전 질문 최대 3개에서 등록 지점과 필요한 근거를 확인합니다. 어종은 질문 또는 화면 선택을 사용합니다. |
| `select_tools` | 첫 라운드에 읽기 전용 스키마 8개를 모델에 제공합니다. 허용 목록, Pydantic 인자, 요청 지점, 이력 요청 범위가 일치하는 호출을 수락합니다. |
| `execute_tools` | 관측, 위험 규칙, 수온 모델, 공식 지침 또는 저장 이력을 조회합니다. 대상과 결과 상태를 기록합니다. |
| `verify_evidence` | 반환 지점과 출처, 관측 시각, 유한 수치 및 같은 지점·관측소·시각에서 중복된 수치의 일치를 확인합니다. 오래된 자료, 저장 대체 자료 및 결측은 답변에 표시합니다. 예측은 별도 블록과 기준일을 사용합니다. |
| `compose` | 모델이 근거 블록 순서와 도입 문구 ID를 선택합니다. 서버는 모든 블록 ID의 중복 및 누락을 검사하고 도구의 원래 근거를 렌더링합니다. |
| `recover` | 미등록 지점은 확인을 요청합니다. 모델 장애나 미완료 조회에는 검증된 결과를 재사용하고 실행하지 않은 읽기 전용 도구로 대체합니다. 실패한 도구와 시간 예산을 초과한 조회는 확인 불가로 표시합니다. |

확인에 필요한 도구의 결과가 부족하면 검증 노드가 추가 도구 선택으로 돌아갑니다. 두 번째 선택에는 누락 도구만 제공합니다. 자료가 결측임을 설명하는 정상 도구 결과는 유효한 근거로 처리합니다. 모델 선택은 두 라운드, 모델 도구 실행은 최대 다섯 건으로 제한하고 동일 도구의 중복 실행을 방지합니다. 모델 HTTP 요청과 새 도구 시작에는 상담 개시 후 55초 예산을 적용합니다. 해양자료 수집과 이미 시작한 DB 조회는 각 서비스의 시간 제한을 사용합니다.

상태는 요청별로 생성합니다. 지점 범위, 검증된 인자, 결과 블록, 출처, 결측 정보, 라운드 수 및 최종 응답을 메모리에서 사용합니다. 영속 체크포인터와 외부 추적을 사용하지 않습니다. API의 `execution.steps`는 LangGraph `updates` 이벤트에서 완료한 노드 이름을 수집한 결과입니다. 화면은 응답 수신 후 실행 경로와 도구별 성공·실패를 표시합니다. 사용자 질문, 모델 내부 추론 및 원시 예외를 실행 기록에 직렬화하지 않습니다.

[공식 Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [공식 ChatOllama 통합 문서](https://docs.langchain.com/oss/python/integrations/chat/ollama)

import json
import re
from dataclasses import dataclass
from math import isfinite
from time import monotonic
from typing import Literal, TypedDict
from urllib.parse import urlsplit

import httpx
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.agent.config import AgentConfig, config
from app.agent.ollama import AgentError, SLOT, TIME_BUDGET
from app.agent.langchain_ollama import LangChainOllama
from app.agent.tools import Block, FarmNotFound, FarmTools, TOOLS, specifications
from app.models.monitoring import ChatRequest

MAX_CALLS = 5
MAX_ROUNDS = 2
BAD_REGION_WORDS = {"현재", "선택한", "이", "해당", "어느", "어떤", "다른", "필요한", "모든", "여러", "전체", "인근", "주변", "우리", "내", "좋은", "있는", "등록", "등록된", "보유", "시연", "데모", "우선", "지역", "비교할"}
REASONS = {
    "timeout": "Ollama 응답 시간이 초과되었습니다.", "unavailable": "Ollama에 연결할 수 없습니다.",
    "busy": "다른 상담이 진행 중입니다.", "model-error": "Ollama 모델 오류가 발생했습니다.",
    "missing-model": "설정된 Ollama 모델을 확인해 주세요.", "invalid-response": "모델 응답을 확인하지 못했습니다.",
    "no-tool": "질문에 필요한 도구 결과를 확보하지 못했습니다.", "invalid-plan": "모델 답변 구성을 검증하지 못했습니다.",
    "tool-error": "필요한 자료를 조회하지 못했습니다.",
    "config": "Ollama 설정을 확인해 주세요.",
}


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intro: Literal[1, 2, 3]
    sections: list[int] = Field(min_length=1, max_length=MAX_CALLS)

INTRO_TEXT = {1: "조회 결과를 정리했습니다.", 2: "확인된 자료를 기준으로 안내드립니다.", 3: "자료와 확인 사항을 함께 정리했습니다."}


def questions_context(tools, request):
    def named(text):
        return tuple(f.id for f in tools.snapshot.farms if f.city in text or re.search(r"\b" + re.escape(f.id) + r"\b", text.lower()))

    text = request.question
    explicit = named(text)
    recent = next((ids for question in reversed(request.previousQuestions) if (ids := named(question))), ())
    # 선택 위치를 직접 지칭하지 않은 후속 질문에 최근 단일 위치를 사용합니다.
    targets = explicit or (recent if len(recent) == 1 else (tools.selected.id,))
    unknown = any(word not in BAD_REGION_WORDS and not named(word)
                  for word in re.findall(r"([가-힣]{2,8})\s*양식장", text))
    return targets, unknown


def asks_history(text):
    return bool(re.search(r"과거|이력|지난|보관", text))


def requested_tools(text):
    if re.search(r"비교|차이", text):
        return ["compare_farms"]
    if re.search(r"가장|전체.*(위험|주의|우선)|위험 알림|알림 이력|(위험|주의)가 필요한 양식장", text):
        return ["get_risk_alerts"]
    if asks_history(text) and "수온" in text and not re.search(r"예측|향후|앞으로", text):
        return ["get_farm_environment"]
    names = []
    if re.search(r"예측|향후|앞으로|며칠|7일|추세", text):
        names.append("get_temperature_forecast")
    if "적조" in text:
        names.append("get_redtide_status")
    guidance = re.search(r"대응|관리|점검|(?:무엇|어떤 (?:점|사항))을\s*확인", text)
    if guidance:
        names.append("search_aquaculture_guidelines")
    if re.search(r"위험|주의 단계|왜 주의|판단", text):
        names.append("analyze_farm_risk")
    if re.search(r"현재.{0,20}(환경|수온)|용존산소|염분|조위|관측값", text) or (
        not names and re.search(r"환경|수온|관측|수치", text)
    ):
        names.append("get_farm_environment")
    if not names and re.search(r"목록|어디.*양식장|등록", text):
        names.append("get_farm_list")
    return names


def finish(blocks, trace, *, model=None, fallback=None, intro=None, started):
    citations = list(dict.fromkeys(citation for block in blocks for citation in block.sources))
    body = "\n\n".join(f"### {block.title}\n" + "\n".join("- " + line for line in block.lines) for block in blocks)
    if intro:
        body = intro + "\n\n" + body
    return {
        "answer": body, "mode": "ollama-tools" if model else "rules-fallback", "model": model,
        "sources": [{"title": title, "url": url} for title, url in citations], "toolCalls": trace,
        "fallbackReason": fallback, "elapsedMs": round((monotonic() - started) * 1000),
    }


def select_args(name, request, targets):
    if name == "compare_farms":
        return {"farm_ids": list(targets)}
    if name == "search_aquaculture_guidelines":
        return {"query": request.question[:100]}
    if name == "get_risk_alerts":
        if asks_history(request.question):
            options = {"include_history": True}
            if not re.search(r"전체|모든", request.question):
                options["farm_id"] = targets[0]
            return options
        return {}
    if name == "get_farm_environment" and asks_history(request.question):
        return {"farm_id": targets[0], "include_history": True}
    if name == "get_farm_list":
        return {}
    return {"farm_id": targets[0]}


def make_plan(runtime, request, conversation, blocks):
    indexed = list(blocks.values())
    references = [{"id": i + 1, "topic": block.title, "facts": " ".join(block.lines)[:420]} for i, block in enumerate(indexed)]
    schema = Plan.model_json_schema()
    sections = schema["properties"]["sections"]
    sections["items"]["enum"] = list(range(1, len(indexed) + 1))
    sections["minItems"] = sections["maxItems"] = len(indexed)
    result = runtime.chat([
        {"role": "system", "content": "Return exactly one JSON object. intro is 1 (조회), 2 (근거 안내), or 3 (확인 사항). sections is every supplied evidence ID, each exactly once, ordered for the latest question. No other fields."},
        *conversation,
        {"role": "user", "content": json.dumps({
            "question": request.question, "verified_tool_results": references,
            "example": {"intro": 1, "sections": list(range(1, len(indexed) + 1))},
        }, ensure_ascii=False)},
    ], schema=schema)
    try:
        plan = Plan.model_validate_json(result["content"])
    except (ValidationError, TypeError):
        raise AgentError("invalid-plan") from None
    if sorted(plan.sections) != list(range(1, len(indexed) + 1)):
        raise AgentError("invalid-plan")
    return [indexed[i - 1] for i in plan.sections], INTRO_TEXT[plan.intro]


class Call(TypedDict):
    name: str
    args: BaseModel
    farmIds: list[str]


class Evidence(TypedDict):
    call: Call
    block: Block


class AgentState(TypedDict, total=False):
    request: ChatRequest
    started: float
    targets: tuple[str, ...]
    required: list[str]
    conversation: list[dict]
    messages: list[dict]
    selected: list[Call]
    results: list[Evidence]
    blocks: dict[str, Block]
    trace: list[dict]
    fallback_trace: list[dict]
    limitations: list[str]
    rounds: int
    reason: str
    clarification: Block
    answer: dict


@dataclass
class AgentContext:
    tools: FarmTools
    settings: AgentConfig | None
    model: LangChainOllama | None
    blocked: str | None


def analyze(state: AgentState, runtime: Runtime[AgentContext]):
    tools, request = runtime.context.tools, state["request"]
    targets, unknown = questions_context(tools, request)
    required = requested_tools(request.question)
    if not required and re.search(r"그곳|그 이유|그럼|앞서|이전 답변|그 양식장", request.question):
        required = next((names for question in reversed(request.previousQuestions)
                         if (names := requested_tools(question))), [])
    updates = {"targets": targets, "required": required, "rounds": 0,
               "blocks": {}, "trace": [], "fallback_trace": [], "limitations": []}
    if unknown or ("compare_farms" in required and len(targets) < 2):
        return {**updates, "clarification": Block("양식장 확인", [
            "요청한 등록 양식장을 확인하지 못했습니다. 비교하려면 등록된 양식장 두 곳을 지정해 주세요."
        ])}
    if runtime.context.blocked:
        return {**updates, "reason": runtime.context.blocked}
    farm_names = ", ".join(f"{farm.id}={farm.city}" for farm in tools.snapshot.farms)
    conversation = [{"role": "user", "content": "이전 질문: " + q} for q in request.previousQuestions]
    system = (
        "Select read-only tools for the latest Korean aquaculture question. Never answer from memory. "
        f"Farms: {farm_names}. Resolved farms: {', '.join(targets)}. "
        f"Requested species: {tools.species or tools.farm(targets[0]).species}. "
        "Use resolved IDs and omit farm_id for all-farm alerts. Pass include_history only when requested. "
        "For guidance search in Korean. No tool is needed for unrelated questions."
    )
    messages = [{"role": "system", "content": system}, *conversation, {"role": "user", "content": request.question}]
    return {**updates, "conversation": conversation, "messages": messages}


def validate_call(state, tools, name, arguments):
    request, targets = state["request"], state["targets"]
    parsed = TOOLS[name][0].model_validate(arguments)
    if name == "compare_farms":
        farm_ids = list(dict.fromkeys(tools.farm(identifier).id for identifier in parsed.farm_ids))
        if set(farm_ids) != set(targets):
            raise FarmNotFound
        parsed = parsed.model_copy(update={"farm_ids": farm_ids})
    elif name == "get_risk_alerts" and parsed.farm_id is None:
        global_request = not asks_history(request.question) or re.search(r"전체|모든", request.question)
        farm_ids = [] if global_request else [targets[0]]
        if farm_ids:
            parsed = parsed.model_copy(update={"farm_id": targets[0]})
    elif hasattr(parsed, "farm_id"):
        if name == "get_risk_alerts" and re.search(r"가장|전체|모든", request.question):
            raise FarmNotFound
        farm_ids = [tools.farm(parsed.farm_id or targets[0]).id]
        if farm_ids[0] not in targets:
            raise FarmNotFound
        parsed = parsed.model_copy(update={"farm_id": farm_ids[0]})
    else:
        farm_ids = []
    if hasattr(parsed, "include_history") and parsed.include_history != asks_history(request.question):
        raise ValueError("history scope")
    if name == "search_aquaculture_guidelines" and not parsed.query.strip():
        raise ValueError("empty query")
    return Call(name=name, args=parsed, farmIds=farm_ids)


def select_tools(state: AgentState, runtime: Runtime[AgentContext]):
    remaining = [name for name in state["required"] if name not in state["blocks"]]
    exposed = remaining if state["rounds"] else list(TOOLS)
    messages = [*state["messages"]]
    if state["rounds"]:
        missing = {name: select_args(name, state["request"], state["targets"]) for name in remaining}
        messages.append({"role": "user", "content": (
            "The verified tools are " + ", ".join(state["blocks"]) + ". "
            "Do not repeat them. Make a native tool call now for each missing item. "
            "Use these arguments: " + json.dumps(missing, ensure_ascii=False)
        )})
    elif remaining:
        messages.append({"role": "user", "content": "질문에서 확인할 근거 도구: " + ", ".join(remaining)})
    updates = {"rounds": state["rounds"] + 1, "selected": []}
    try:
        result = runtime.context.model.chat(messages, tools=specifications(exposed))
    except AgentError as error:
        return {**updates, "reason": str(error)}
    calls = result.get("tool_calls")
    if not isinstance(calls, list):
        return {**updates, "reason": "invalid-response"}
    seen = {call["name"] for call in state["trace"]}
    for item in calls[:MAX_CALLS]:
        function = item.get("function") if isinstance(item, dict) else None
        name = function.get("name") if isinstance(function, dict) else None
        if name not in exposed or name in seen or (remaining and name not in remaining):
            continue
        try:
            args = function.get("arguments")
            call = validate_call(state, runtime.context.tools, name, args)
        except (ValidationError, FarmNotFound, ValueError):
            continue
        updates["selected"].append(call)
        seen.add(name)
        if len(state["trace"]) + len(updates["selected"]) >= MAX_CALLS:
            break
    return updates


def run_tool(tools, call):
    name = call["name"]
    try:
        block = tools.execute(name, call["args"])
    except FarmNotFound:
        return None, "not-found"
    except (SQLAlchemyError, OSError, httpx.HTTPError, RuntimeError, ValueError):
        return None, "error"
    return block, "ok"


def execute_tools(state: AgentState, runtime: Runtime[AgentContext]):
    trace, results, reason = [*state["trace"]], [], ""
    for call in state["selected"]:
        if monotonic() >= state["started"] + TIME_BUDGET:
            reason = "timeout"
            break
        block, outcome = run_tool(runtime.context.tools, call)
        trace.append({"name": call["name"], "farmIds": call["farmIds"], "outcome": outcome})
        if block is not None:
            results.append(Evidence(call=call, block=block))
    return {"trace": trace, "results": results, "reason": reason}


def verify_evidence(state: AgentState, runtime: Runtime[AgentContext]):
    blocks = dict(state["blocks"])
    limitations = list(state["limitations"])
    observations = {
        (farm, metric, item.source, item.station.code, item.observedAt): (item.value, item.unit)
        for block in blocks.values() for farm, metric, item in block.observations
    }
    for result in state["results"]:
        call, block = result["call"], result["block"]
        name = call["name"]
        if (set(call["farmIds"]) != set(block.farms) or not block.lines
                or any(urlsplit(url).scheme != "https" or not urlsplit(url).hostname for _, url in block.sources)):
            limitations.append(name)
            continue
        readings = {}
        invalid = False
        for farm, metric, item in block.observations:
            key = (farm, metric, item.source, item.station.code, item.observedAt)
            value = (item.value, item.unit)
            if (item.observedAt.tzinfo is None or item.observedAt > runtime.context.tools.live.now
                    or not item.source or not block.sources or not isfinite(item.value)
                    or observations.get(key, value) != value or readings.get(key, value) != value):
                invalid = True
                break
            readings[key] = value
        if invalid:
            limitations.append(name)
            continue
        observations.update(readings)
        blocks[name] = block
        if (any(item.storedFallback or item.freshness != "current" for _, _, item in block.observations)
                or any(re.search(r"자료 없음|자료가 없|오래된 자료|저장 자료|확인 불가|판단 보류|예측 보류|미확인 항목|조회할 수 없|찾지 못", line)
                       for line in block.lines)):
            limitations.append(name)
    return {"blocks": blocks, "limitations": list(dict.fromkeys(limitations))}


def after_verify(state: AgentState):
    if state.get("reason"):
        return "recover"
    if state["blocks"] and all(name in state["blocks"] for name in state["required"]):
        return "compose"
    if state["required"] and state["rounds"] < MAX_ROUNDS and len(state["trace"]) < MAX_CALLS:
        return "select_tools"
    return "recover"


def compose(state: AgentState, runtime: Runtime[AgentContext]):
    try:
        answer, intro = make_plan(runtime.context.model, state["request"], state["conversation"], state["blocks"])
    except AgentError as error:
        return {"reason": str(error)}
    return {"answer": finish(answer, state["trace"], model=runtime.context.settings.model,
                             intro=intro, started=state["started"])}


def recover(state: AgentState, runtime: Runtime[AgentContext]):
    reason = state.get("reason") or ("tool-error" if any(
        call["outcome"] == "error" for call in state["trace"]
    ) else "no-tool")
    answer_blocks, fallback_trace = [], []
    if state.get("clarification"):
        answer_blocks.append(state["clarification"])
        message = "양식장 확인 필요"
    else:
        message = REASONS.get(reason, REASONS["invalid-response"])
        for name in state["required"] or state["blocks"]:
            if name in state["blocks"]:
                answer_blocks.append(state["blocks"][name])
                continue
            if any(call["name"] == name for call in state["trace"]) or monotonic() >= state["started"] + TIME_BUDGET:
                answer_blocks.append(Block("자료 조회", ["확인 가능한 자료를 확보하지 못했습니다."]))
                continue
            try:
                call = validate_call(state, runtime.context.tools, name, select_args(name, state["request"], state["targets"]))
                block, outcome = run_tool(runtime.context.tools, call)
                fallback_trace.append({"name": name, "farmIds": call["farmIds"], "outcome": outcome})
            except (ValidationError, FarmNotFound, ValueError):
                block = None
            answer_blocks.append(block or Block("자료 조회", ["확인 가능한 자료를 확보하지 못했습니다."]))
        if not answer_blocks:
            answer_blocks.append(Block("상담 범위", ["등록 양식장의 해양환경, 위험도, 수온 전망 또는 공식 대응 지침을 질문해 주세요."]))
    return {"fallback_trace": fallback_trace, "answer": finish(
        answer_blocks, state["trace"], fallback=message, started=state["started"]
    )}


def create_graph():
    graph = StateGraph(AgentState, context_schema=AgentContext)
    for node in (analyze, select_tools, execute_tools, verify_evidence, compose, recover):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "analyze")
    graph.add_conditional_edges("analyze", lambda state: (
        "recover" if state.get("clarification") or state.get("reason") else "select_tools"
    ), ["recover", "select_tools"])
    graph.add_conditional_edges("select_tools", lambda state: (
        "recover" if state.get("reason") else "execute_tools"
    ), ["recover", "execute_tools"])
    graph.add_edge("execute_tools", "verify_evidence")
    graph.add_conditional_edges("verify_evidence", after_verify, ["recover", "select_tools", "compose"])
    graph.add_conditional_edges("compose", lambda state: "recover" if state.get("reason") else END, ["recover", END])
    graph.add_edge("recover", END)
    return graph.compile()


GRAPH = create_graph()


def respond(tools, request, settings=None, runtime_factory=None):
    started = monotonic()
    blocked = None
    try:
        settings = settings or config()
    except ValueError:
        blocked = "config"
    if settings is not None and not settings.enabled:
        return None
    acquired = blocked is None and SLOT.acquire(blocking=False)
    if blocked is None and not acquired:
        blocked = "busy"
    try:
        with tracing_context(enabled=False):
            model = None
            if acquired:
                model = runtime_factory(settings) if runtime_factory else LangChainOllama(settings, started + TIME_BUDGET)
            context = AgentContext(tools, settings, model, blocked)
            state = {"request": request, "started": started}
            steps = []
            for mode, event in GRAPH.stream(state, context=context, stream_mode=["updates", "values"]):
                if mode == "updates":
                    steps.extend(event)
                else:
                    state = event
            return {**state["answer"], "execution": {
                "framework": "LangGraph", "integration": "LangChain", "model": settings.model if settings else None,
                "steps": steps, "rounds": state["rounds"], "limitations": state["limitations"],
                "fallbackToolCalls": state["fallback_trace"],
            }}
    finally:
        if acquired:
            SLOT.release()

import json
import re
from time import monotonic
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.agent.config import config
from app.agent.ollama import AgentError, Ollama, SLOT
from app.agent.tools import Block, FarmNotFound, TOOLS, specifications

MAX_CALLS = 5
BAD_REGION_WORDS = {"현재", "선택한", "이", "해당", "어느", "어떤", "다른", "필요한", "모든", "여러", "전체", "인근", "주변", "우리", "내", "좋은", "있는", "등록", "등록된", "보유"}
REASONS = {
    "timeout": "Ollama 응답 시간이 초과되었습니다.", "unavailable": "Ollama에 연결할 수 없습니다.",
    "busy": "다른 상담이 진행 중입니다.", "model-error": "Ollama 모델 오류가 발생했습니다.",
    "missing-model": "설정된 Ollama 모델을 확인해 주세요.", "invalid-response": "모델 응답을 확인하지 못했습니다.",
    "no-tool": "질문에 필요한 도구 결과를 확보하지 못했습니다.", "invalid-plan": "모델 답변 구성을 검증하지 못했습니다.",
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
    return targets, unknown and not explicit


def asks_history(text):
    return bool(re.search(r"과거|이력|지난|보관", text))


def requested_tools(text):
    if re.search(r"비교|차이", text):
        return ["compare_farms"]
    if re.search(r"가장|전체.*(위험|주의)|위험 알림|알림 이력|(위험|주의)가 필요한 양식장", text):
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
    if not names and re.search(r"수온|용존산소|염분|조위|관측|수치", text):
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


def fallback(tools, request, targets, required, trace, reason, started, blocks=None):
    answer_blocks = []
    for name in required or ["analyze_farm_risk"]:
        if blocks and name in blocks:
            answer_blocks.append(blocks[name])
            continue
        try:
            options = TOOLS[name][0].model_validate(select_args(name, request, targets))
            block = tools.execute(name, options)
        except (ValidationError, FarmNotFound):
            block = Block("양식장 확인", ["비교할 등록 양식장 두 곳 또는 올바른 양식장 이름을 지정해 주세요."])
        answer_blocks.append(block)
    return finish(answer_blocks, trace, fallback=REASONS.get(reason, REASONS["invalid-response"]), started=started)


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


def converse(tools, request, runtime, targets, required, trace, blocks):
    farm_names = ", ".join(f"{f.id}={f.city}" for f in tools.snapshot.farms)
    conversation = [{"role": "user", "content": "이전 질문: " + q} for q in request.previousQuestions[-3:]]
    system = (
        "You are AquaGuard's Korean aquaculture agent. Call functions. Never answer from memory. "
        "Call the most relevant tools for the latest question, in one turn if possible. "
        f"Farm IDs: {farm_names}. Resolved farm IDs for latest question: {', '.join(targets)}. "
        "Specify farm_id for a specific site; for the highest city-wide risk use all-farm alerts. "
        "For historical observations or alerts (과거, 이력, 지난, 보관), pass include_history=true. "
        "For comparison pass farm_ids explicitly. For how-to guidance search official guidelines in Korean."
    )
    messages = [{"role": "system", "content": system}, *conversation, {"role": "user", "content": request.question}]
    for round_index in range(2):
        remaining = [name for name in required if name not in blocks]
        # 첫 호출은 모델이 허용 목록에서 선택합니다. 다음 호출은 부족한 근거를 요청합니다.
        exposed = list(TOOLS) if round_index == 0 or not remaining else remaining
        if round_index and remaining:
            messages.append({"role": "user", "content": "아직 확인되지 않은 질문의 근거를 조회해 주세요: " + ", ".join(remaining)})
        result = runtime.chat(messages, tools=specifications(exposed))
        calls = result.get("tool_calls")
        if not isinstance(calls, list):
            raise AgentError("invalid-response")
        safe_calls = []
        responses = []
        for item in calls[:MAX_CALLS - len(trace)]:
            if not isinstance(item, dict):
                continue
            fn = item.get("function")
            if not isinstance(fn, dict) or not isinstance(fn.get("name"), str):
                continue
            name = fn["name"]
            if name not in exposed or name in blocks:
                continue
            args = fn.get("arguments")
            try:
                parsed = TOOLS[name][0].model_validate(args) if isinstance(args, dict) else TOOLS[name][0].model_validate_json(args)
            except (ValidationError, TypeError):
                continue
            if name == "get_risk_alerts" and re.search(r"가장|전체", request.question) and parsed.farm_id is not None:
                continue
            if name in ("get_risk_alerts", "get_farm_environment") and parsed.include_history != asks_history(request.question):
                continue
            if name == "get_risk_alerts" and parsed.include_history and not re.search(r"전체|모든", request.question):
                if parsed.farm_id is None:
                    continue
            if name == "search_aquaculture_guidelines" and not parsed.query.strip():
                continue
            try:
                block = tools.execute(name, parsed)
            except FarmNotFound:
                trace.append({"name": name, "farmIds": [], "outcome": "not-found"})
                continue
            trace.append({"name": name, "farmIds": list(block.farms), "outcome": "ok"})
            matching = not block.farms or (
                set(targets).issubset(block.farms) if name == "compare_farms" else set(block.farms).issubset(targets)
            )
            if matching and (not required or name in required):
                blocks[name] = block
            safe_calls.append({"function": {"name": name, "arguments": parsed.model_dump(exclude_none=True)}})
            responses.append({"role": "tool", "tool_name": name,
                              "content": json.dumps({"title": block.title, "matching": matching, "facts": block.lines[:2]}, ensure_ascii=False)[:450]})
        if blocks and (not required or all(name in blocks for name in required)):
            return make_plan(runtime, request, conversation, blocks)
        if len(trace) >= MAX_CALLS:
            break
        if safe_calls:
            messages.append({"role": "assistant", "content": "", "tool_calls": safe_calls})
            messages.extend(responses)
    raise AgentError("no-tool")


def respond(tools, request, settings=None, runtime_factory=None):
    started = monotonic()
    targets, unknown = questions_context(tools, request)
    required = requested_tools(request.question)
    trace, blocks = [], {}
    if unknown or ("compare_farms" in required and len(targets) < 2):
        return finish([Block("양식장 확인", ["요청한 이름에 해당하는 등록 양식장을 찾지 못했습니다. 등록된 이름을 확인해 주세요."])],
                      trace, fallback="양식장 확인 필요", started=started)
    try:
        settings = settings or config()
    except ValueError:
        return fallback(tools, request, targets, required, trace, "config", started)
    if not settings.enabled:
        return None
    if not SLOT.acquire(blocking=False):
        return fallback(tools, request, targets, required, trace, "busy", started)
    try:
        with httpx.Client(trust_env=False) as client:
            runtime = runtime_factory(settings, client) if runtime_factory else Ollama(settings, client, started + 55)
            answer, intro = converse(tools, request, runtime, targets, required, trace, blocks)
        return finish(answer, trace, model=settings.model, intro=intro, started=started)
    except AgentError as error:
        return fallback(tools, request, targets, required, trace, str(error), started, blocks)
    finally:
        SLOT.release()

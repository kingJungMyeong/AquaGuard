import json
from datetime import datetime

import httpx
import pytest

from app.agent.config import AgentConfig
from app.agent.knowledge import entries, search
from app.agent.ollama import AgentError, Ollama, SLOT
from app.agent.service import requested_tools, respond
from app.agent.tools import FarmTools
from app.data.provider import get_snapshot
from app.marine.service import LiveData
from app.marine.types import KST


@pytest.mark.parametrize(("question", "tool"), [
    ("저수온 상황에서 어떤 점을 확인해야 하나요?", "search_aquaculture_guidelines"),
    ("현재 주의가 필요한 양식장은 어디인가요?", "get_risk_alerts"),
])
def test_final_demo_questions_select_the_expected_tool(question, tool):
    assert requested_tools(question) == [tool]
from app.models.monitoring import ChatRequest

CONFIG = AgentConfig(True, "ollama", "http://127.0.0.1:11434", "test", 4096)
SNAPSHOT = get_snapshot()
TOOLS = FarmTools(SNAPSHOT, LiveData([], datetime(2026, 11, 29, tzinfo=KST)), SNAPSHOT.farms[0], None, lambda _: [])


def call(name, **arguments):
    return {"function": {"name": name, "arguments": arguments}}


def mock_runtime(*results):
    class Runtime:
        def chat(self, messages, **params):
            result = next(replies)
            if isinstance(result, Exception):
                raise result
            return result
    replies = iter(results)
    return lambda *_: Runtime()


def request(text, **kwargs):
    return ChatRequest(farmId="tongyeong", question=text, **kwargs)


def test_real_tool_results_are_the_only_source_of_numbers_and_risk():
    agent = mock_runtime(
        {"tool_calls": [call("analyze_farm_risk", farm_id="tongyeong")], "content": "위험 단계 99"},
        {"content": '{"intro":1,"sections":[1]}'},
    )
    result = respond(TOOLS, request("통영 양식장의 위험 단계는?"), CONFIG, agent)
    assert result["mode"] == "ollama-tools" and "판단 보류" in result["answer"]
    assert "99" not in result["answer"] and result["toolCalls"][0]["name"] == "analyze_farm_risk"


def test_multiple_tools_and_no_thinking_from_model():
    agent = mock_runtime(
        {"tool_calls": [call("analyze_farm_risk", farm_id="tongyeong"),
                        call("get_temperature_forecast", farm_id="tongyeong")]},
        {"content": '{"intro":1,"sections":[2,1]}', "thinking": "invisible"},
    )
    result = respond(TOOLS, request("통영의 위험과 7일 예측"), CONFIG, agent)
    assert len(result["toolCalls"]) == 2 and result["mode"] == "ollama-tools"
    assert result["answer"].index("수온 예측") < result["answer"].index("위험도")
    assert "invisible" not in result["answer"]


def test_invalid_section_plan_falls_back_without_altering_observations():
    agent = mock_runtime({"tool_calls": [call("get_farm_environment", farm_id="tongyeong")]},
                         {"content": '{"intro":"정상이고 산소는 99입니다.","sections":[1]}'})
    result = respond(TOOLS, request("통영 용존산소 수치는?"), CONFIG, agent)
    assert result["mode"] == "rules-fallback"
    assert "용존산소 자료 없음" in result["answer"] and "99" not in result["answer"]
    assert result["toolCalls"][0]["outcome"] == "ok"


def test_follow_up_uses_named_farm_from_last_question():
    agent = mock_runtime({"tool_calls": [call("get_farm_environment", farm_id="geoje")]},
                         {"content": '{"intro":1,"sections":[1]}'})
    result = respond(TOOLS, request("그곳의 수온은?", previousQuestions=["거제 양식장 위험 단계는?"]), CONFIG, agent)
    assert result["mode"] == "ollama-tools" and result["toolCalls"][0]["farmIds"] == ["geoje"]


@pytest.mark.parametrize("text", ["서울 양식장의 수온은?", "통영과 서울 양식장을 비교해 주세요"])
def test_unknown_farm_does_not_fabricate_a_match(text):
    result = respond(TOOLS, request(text), CONFIG, mock_runtime())
    assert result["mode"] == "rules-fallback" and not result["toolCalls"]
    assert "확인" in result["answer"] and "통영 산양" not in result["answer"]


def test_unavailable_ollama_and_missing_red_tide():
    result = respond(TOOLS, request("현재 적조가 발생했나요?"), CONFIG, mock_runtime(AgentError("unavailable")))
    assert result["mode"] == "rules-fallback" and "확인 불가" in result["answer"] and "미발생" not in result["answer"]
    assert result["toolCalls"] == []


def test_disallowed_tool_and_unsafe_arguments_are_not_executed():
    agent = mock_runtime({"tool_calls": [call("run_shell", command="test"), call("get_farm_environment", extra="reject")]}, {"tool_calls": []})
    result = respond(TOOLS, request("수온"), CONFIG, agent)
    assert result["mode"] == "rules-fallback" and result["toolCalls"] == []


def test_single_model_slot_and_local_fallback():
    assert SLOT.acquire(blocking=False)
    try:
        result = respond(TOOLS, request("용존산소 수치는?"), CONFIG, mock_runtime())
        assert "진행 중" in result["fallbackReason"] and "용존산소 자료 없음" in result["answer"]
    finally:
        SLOT.release()


def test_guideline_retrieval_and_scope():
    assert len(entries()) == 9
    found = search("저수온 상황에서 무엇을 확인해야 하나요?")
    assert found[0]["id"] == "cold" and all(item["url"].startswith("https://") and item["conditions"] for item in found)
    assert not search("화성 체류")


def test_httpx_timeout_and_no_thinking_handoff():
    def handler(request):
        body = json.loads(request.content)
        assert body["options"]["num_ctx"] == 4096 and body["think"] is False
        raise httpx.ReadTimeout("time")
    with httpx.Client(transport=httpx.MockTransport(handler)) as client, pytest.raises(AgentError, match="timeout"):
        Ollama(CONFIG, client).chat([{"role": "user", "content": "질문"}])

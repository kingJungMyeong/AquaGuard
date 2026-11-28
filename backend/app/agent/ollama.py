from threading import BoundedSemaphore
from time import monotonic

import httpx

SLOT = BoundedSemaphore(1)
TIME_BUDGET = 55


class AgentError(Exception):
    pass


def status(settings):
    base = dict(enabled=settings.enabled, model=settings.model, context=settings.context)
    if not settings.enabled:
        return {**base, "connected": False, "installed": False, "state": "disabled"}
    try:
        with httpx.Client(timeout=2.0, trust_env=False) as client:
            r = client.get(settings.url + "/api/tags")
            r.raise_for_status()
            names = {item.get("name") or item.get("model") for item in r.json()["models"]}
        installed = settings.model in names
        return {**base, "connected": True, "installed": installed,
                "state": "ready" if installed else "missing-model"}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return {**base, "connected": False, "installed": False, "state": "unavailable"}


class Ollama:
    def __init__(self, settings, client, deadline=None):
        self.settings, self.client = settings, client
        self.deadline = deadline or monotonic() + TIME_BUDGET

    def chat(self, messages, *, tools=None, schema=None):
        remaining = self.deadline - monotonic()
        if remaining <= 0:
            raise AgentError("timeout")
        body = {
            "model": self.settings.model, "messages": messages, "stream": False, "think": False,
            "keep_alive": "10m", "options": {"num_ctx": self.settings.context, "num_predict": 256 if tools else 96,
                                            "temperature": 0, "seed": 21},
        }
        if tools:
            body["tools"] = tools
        if schema:
            body["format"] = schema
        try:
            response = self.client.post(self.settings.url + "/api/chat", json=body,
                                        timeout=httpx.Timeout(remaining, connect=min(2.0, remaining)))
            response.raise_for_status()
            payload = response.json()
            message = payload["message"]
            if payload.get("done") is not True or message.get("role") != "assistant":
                raise AgentError("invalid-response")
            # thinking을 보관하거나 다음 요청 또는 UI로 보내지 않습니다.
            return {"role": "assistant", "content": message.get("content", ""),
                    "tool_calls": message.get("tool_calls") or []}
        except httpx.TimeoutException:
            raise AgentError("timeout") from None
        except httpx.HTTPStatusError as error:
            raise AgentError("missing-model" if error.response.status_code == 404 else "model-error") from None
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            raise AgentError("unavailable") from None

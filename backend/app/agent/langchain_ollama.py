from time import monotonic

import httpx
from langchain.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from ollama import ResponseError
from pydantic import ValidationError

from app.agent.ollama import AgentError


class LangChainOllama:
    def __init__(self, settings, deadline):
        self.settings = settings
        self.deadline = deadline

    def chat(self, messages, *, tools=None, schema=None):
        remaining = self.deadline - monotonic()
        if remaining <= 0:
            raise AgentError("timeout")
        converted = [
            (SystemMessage if message["role"] == "system" else HumanMessage)(content=message["content"])
            for message in messages
        ]
        model = ChatOllama(
            model=self.settings.model, base_url=self.settings.url, reasoning=False,
            num_ctx=self.settings.context, num_predict=256 if tools else 96, temperature=0, seed=21,
            keep_alive="10m", client_kwargs={
                "trust_env": False, "follow_redirects": False,
                "timeout": httpx.Timeout(remaining, connect=min(2.0, remaining)),
            },
        )
        try:
            if schema is not None:
                # make_plan validates the JSON and ensures that every evidence ID is used exactly once.
                response = model.with_structured_output(
                    schema, method="json_schema", include_raw=True
                ).invoke(converted, stream=False)
                if response["parsing_error"] is not None:
                    raise AgentError("invalid-plan")
                return {"content": response["raw"].content}
            response = model.bind_tools(tools).invoke(converted, stream=False)
            return {"tool_calls": [
                {"function": {"name": call["name"], "arguments": call["args"]}}
                for call in response.tool_calls
            ]}
        except httpx.TimeoutException:
            raise AgentError("timeout") from None
        except ResponseError as error:
            raise AgentError("missing-model" if error.status_code == 404 else "model-error") from None
        except (httpx.HTTPError, ConnectionError):
            raise AgentError("unavailable") from None
        except (ValidationError, ValueError, TypeError):
            raise AgentError("invalid-response") from None

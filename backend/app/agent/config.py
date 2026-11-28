import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values


@dataclass(frozen=True)
class AgentConfig:
    enabled: bool
    provider: str
    url: str
    model: str
    context: int


def config() -> AgentConfig:
    local = dotenv_values(Path(__file__).resolve().parents[2] / ".env", interpolate=False)
    def setting(name, default):
        return (os.environ.get(name, local.get(name)) or default).strip()
    url = setting("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or parts.hostname not in ("127.0.0.1", "localhost", "::1") or (
        parts.username or parts.password or parts.path or parts.query or parts.fragment
    ):
        raise ValueError("Ollama 주소는 루프백 기본 주소여야 합니다.")
    if parts.port is not None and parts.port < 1:
        raise ValueError("Ollama 포트를 확인해 주세요.")
    context = int(setting("OLLAMA_NUM_CTX", "4096"))
    if not 2048 <= context <= 8192:
        raise ValueError("Ollama 문맥 설정 범위를 확인해 주세요.")
    provider = setting("LLM_PROVIDER", "ollama").lower()
    enabled = setting("AI_AGENT_ENABLED", "false").lower() in ("true", "1")
    return AgentConfig(enabled and provider == "ollama", provider, url,
                       setting("OLLAMA_MODEL", "qwen3.5:4b-q4_K_M"), context)

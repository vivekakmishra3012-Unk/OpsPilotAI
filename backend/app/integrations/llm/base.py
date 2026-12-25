"""Model-agnostic LLM provider interfaces and telemetry result types."""

from dataclasses import dataclass
from typing import Protocol


class LLMError(RuntimeError):
    """Raised when an LLM provider fails, times out, or is unconfigured."""


@dataclass(frozen=True)
class LLMMessage:
    role: str  # "user" | "assistant"
    content: str


@dataclass(frozen=True)
class LLMRequest:
    system_prompt: str
    messages: list[LLMMessage]
    temperature: float = 0.1
    max_output_tokens: int = 1200
    response_json: bool = False


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    fallback_used: bool = False
    fallback_reason: str | None = None


class LLMProvider(Protocol):
    provider_name: str
    model_name: str

    async def generate(self, request: LLMRequest) -> LLMResponse: ...

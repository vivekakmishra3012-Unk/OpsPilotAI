"""Unit tests for the free local Ollama LLM adapter."""

import httpx
import pytest

from app.integrations.llm.base import LLMError, LLMMessage, LLMRequest
from app.integrations.llm.providers import OllamaProvider


@pytest.mark.asyncio
async def test_ollama_provider_parses_chat_response(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class _FakeResponse:
        status_code = 200

        def json(self) -> dict[str, object]:
            return {
                "message": {"role": "assistant", "content": '{"summary": "Bearing wear detected"}'},
                "prompt_eval_count": 42,
                "eval_count": 11,
            }

    class _FakeAsyncClient:
        def __init__(self, timeout: float = 120.0) -> None:
            captured["timeout"] = timeout

        async def __aenter__(self) -> "_FakeAsyncClient":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, json: dict[str, object]) -> _FakeResponse:
            captured["url"] = url
            captured["payload"] = json
            return _FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)

    provider = OllamaProvider(base_url="http://localhost:11434/", model="qwen2.5:3b")
    res = await provider.generate(
        LLMRequest(
            system_prompt="Return strict JSON.",
            messages=[LLMMessage(role="user", content="Analyze M-102")],
            response_json=True,
        )
    )
    assert res.provider == "ollama"
    assert res.model == "qwen2.5:3b"
    assert res.input_tokens == 42
    assert res.output_tokens == 11
    assert "Bearing wear" in res.text
    assert captured["url"] == "http://localhost:11434/api/chat"
    assert captured["payload"]["format"] == "json"  # type: ignore[index]


@pytest.mark.asyncio
async def test_ollama_provider_reports_unreachable_host(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FailingAsyncClient:
        def __init__(self, timeout: float = 120.0) -> None:
            pass

        async def __aenter__(self) -> "_FailingAsyncClient":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, json: dict[str, object]) -> object:
            raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx, "AsyncClient", _FailingAsyncClient)

    provider = OllamaProvider(base_url="http://localhost:11434", model="qwen2.5:3b")
    with pytest.raises(LLMError, match="ollama pull qwen2.5:3b"):
        await provider.generate(
            LLMRequest(
                system_prompt="Test",
                messages=[LLMMessage(role="user", content="Hello")],
            )
        )

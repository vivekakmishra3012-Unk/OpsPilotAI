"""REST httpx adapters for Ollama (local), Gemini, OpenAI, and Anthropic."""

import logging

import httpx

from app.core.config import get_settings
from app.integrations.llm.base import LLMError, LLMProvider, LLMRequest, LLMResponse

logger = logging.getLogger("opspilot.llm")


class GeminiProvider:
    provider_name = "gemini"

    def __init__(self, api_key: str, model: str = "gemini-3.5-flash") -> None:
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not configured.")
        self.api_key = api_key
        self.model_name = model

    async def generate(self, request: LLMRequest) -> LLMResponse:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:generateContent"
        )
        gen_cfg: dict[str, object] = {
            "temperature": request.temperature,
            "maxOutputTokens": request.max_output_tokens,
        }
        if request.response_json:
            gen_cfg["responseMimeType"] = "application/json"

        payload = {
            "system_instruction": {"parts": [{"text": request.system_prompt}]},
            "contents": [
                {
                    "role": "model" if m.role == "assistant" else "user",
                    "parts": [{"text": m.content}],
                }
                for m in request.messages
            ],
            "generationConfig": gen_cfg,
        }
        async with httpx.AsyncClient(timeout=35.0) as client:
            res = await client.post(
                url, json=payload, headers={"x-goog-api-key": self.api_key}
            )
        if res.status_code != 200:
            raise LLMError(f"Gemini API error (HTTP {res.status_code}).")
        data = res.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise LLMError("Gemini returned no candidates.")
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(str(p.get("text", "")) for p in parts).strip()
        usage = data.get("usageMetadata") or {}
        return LLMResponse(
            text=text,
            provider=self.provider_name,
            model=self.model_name,
            input_tokens=int(usage.get("promptTokenCount", 0)),
            output_tokens=int(usage.get("candidatesTokenCount", 0)),
        )


class OpenAIProvider:
    provider_name = "openai"

    def __init__(self, api_key: str, model: str = "gpt-4o-mini") -> None:
        if not api_key:
            raise LLMError("OPENAI_API_KEY is not configured.")
        self.api_key = api_key
        self.model_name = model

    async def generate(self, request: LLMRequest) -> LLMResponse:
        msgs = [{"role": "system", "content": request.system_prompt}]
        msgs.extend({"role": m.role, "content": m.content} for m in request.messages)
        payload: dict[str, object] = {
            "model": self.model_name,
            "messages": msgs,
            "temperature": request.temperature,
            "max_tokens": request.max_output_tokens,
        }
        if request.response_json:
            payload["response_format"] = {"type": "json_object"}
        async with httpx.AsyncClient(timeout=35.0) as client:
            res = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
            )
        if res.status_code != 200:
            raise LLMError(f"OpenAI API error (HTTP {res.status_code}).")
        data = res.json()
        choices = data.get("choices") or []
        if not choices:
            raise LLMError("OpenAI returned no choices.")
        text = str(choices[0].get("message", {}).get("content", "")).strip()
        usage = data.get("usage") or {}
        return LLMResponse(
            text=text,
            provider=self.provider_name,
            model=self.model_name,
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
        )


class AnthropicProvider:
    provider_name = "anthropic"

    def __init__(self, api_key: str, model: str = "claude-haiku-5-5") -> None:
        if not api_key:
            raise LLMError("ANTHROPIC_API_KEY is not configured.")
        self.api_key = api_key
        self.model_name = model

    async def generate(self, request: LLMRequest) -> LLMResponse:
        payload = {
            "model": self.model_name,
            "system": request.system_prompt,
            "max_tokens": request.max_output_tokens,
            "temperature": request.temperature,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
        }
        async with httpx.AsyncClient(timeout=35.0) as client:
            res = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                },
                json=payload,
            )
        if res.status_code != 200:
            raise LLMError(f"Anthropic API error (HTTP {res.status_code}).")
        data = res.json()
        blocks = data.get("content") or []
        text = "".join(str(b.get("text", "")) for b in blocks if b.get("type") == "text").strip()
        usage = data.get("usage") or {}
        return LLMResponse(
            text=text,
            provider=self.provider_name,
            model=self.model_name,
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
        )


class FallbackLLMClient:
    """Explicitly records fallback events instead of silently swapping LLM providers."""

    def __init__(self, primary: LLMProvider, fallback: LLMProvider | None = None) -> None:
        self.primary = primary
        self.fallback = fallback

    async def generate(self, request: LLMRequest) -> LLMResponse:
        try:
            return await self.primary.generate(request)
        except Exception as exc:
            if self.fallback is None:
                raise
            reason = f"{self.primary.provider_name} failed ({type(exc).__name__}): {exc}"
            logger.warning(
                "LLM fallback triggered",
                extra={
                    "extra_fields": {
                        "primary": self.primary.provider_name,
                        "fallback": self.fallback.provider_name,
                        "reason": reason[:200],
                    }
                },
            )
            res = await self.fallback.generate(request)
            return LLMResponse(
                text=res.text,
                provider=res.provider,
                model=res.model,
                input_tokens=res.input_tokens,
                output_tokens=res.output_tokens,
                fallback_used=True,
                fallback_reason=reason,
            )


class OllamaProvider:
    """Free local LLM adapter using Ollama REST API (zero API keys required)."""

    provider_name = "ollama"

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "qwen2.5:3b") -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model

    async def generate(self, request: LLMRequest) -> LLMResponse:
        msgs = [{"role": "system", "content": request.system_prompt}]
        msgs.extend({"role": m.role, "content": m.content} for m in request.messages)
        payload: dict[str, object] = {
            "model": self.model_name,
            "messages": msgs,
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_output_tokens,
            },
        }
        if request.response_json:
            payload["format"] = "json"
        url = f"{self.base_url}/api/chat"
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                res = await client.post(url, json=payload)
        except httpx.HTTPError as exc:
            raise LLMError(
                f"Could not connect to Ollama at {self.base_url}. "
                f"Start Ollama and run `ollama pull {self.model_name}` ({type(exc).__name__})."
            ) from exc
        if res.status_code != 200:
            raise LLMError(
                f"Ollama error (HTTP {res.status_code}). "
                f"Ensure model '{self.model_name}' is pulled (`ollama pull {self.model_name}`)."
            )
        data = res.json()
        text = str((data.get("message") or {}).get("content", "")).strip()
        if not text:
            raise LLMError("Ollama returned an empty response.")
        return LLMResponse(
            text=text,
            provider=self.provider_name,
            model=self.model_name,
            input_tokens=int(data.get("prompt_eval_count", 0)),
            output_tokens=int(data.get("eval_count", 0)),
        )


def _build_provider(name: str) -> LLMProvider | None:
    s = get_settings()
    if name == "ollama":
        return OllamaProvider(s.ollama_base_url, s.ollama_model)
    if name == "gemini" and s.gemini_api_key:
        return GeminiProvider(s.gemini_api_key, s.gemini_model)
    if name == "openai" and s.openai_api_key:
        return OpenAIProvider(s.openai_api_key, s.openai_model)
    if name == "anthropic" and s.anthropic_api_key:
        return AnthropicProvider(s.anthropic_api_key, s.anthropic_model)
    return None


def get_llm_client() -> FallbackLLMClient | None:
    """Return configured FallbackLLMClient or None if no API key is configured."""
    s = get_settings()
    primary = _build_provider(s.llm_primary_provider)
    if primary is None:
        return None
    fallback = (
        _build_provider(s.llm_fallback_provider) if s.llm_fallback_provider != "none" else None
    )
    return FallbackLLMClient(primary=primary, fallback=fallback)

"""Unit and security tests for Phase 3 AI Copilot, LLM fallback, and citation verification."""

import json
import uuid

import httpx
import pytest

from app.integrations.llm import FallbackLLMClient, LLMError, LLMRequest, LLMResponse
from app.main import app
from app.rag.prompts import COPILOT_RAG_PROMPT_VERSION, COPILOT_RAG_SYSTEM_PROMPT
from app.rag.retrieval import RetrievalCandidate
from app.services.copilot import (
    generate_grounded_reply,
    parse_and_verify_epistemic_output,
)


class _FailingProvider:
    provider_name = "primary_mock"
    model_name = "mock-1"

    async def generate(self, _request: LLMRequest) -> LLMResponse:
        raise LLMError("Simulated upstream 503")


class _StaticProvider:
    provider_name = "fallback_mock"
    model_name = "mock-2"

    def __init__(self, text: str) -> None:
        self.text = text

    async def generate(self, _request: LLMRequest) -> LLMResponse:
        return LLMResponse(
            text=self.text,
            provider=self.provider_name,
            model=self.model_name,
            input_tokens=120,
            output_tokens=60,
        )


def _sample_candidates() -> list[RetrievalCandidate]:
    return [
        RetrievalCandidate(
            chunk_id="c1",
            document_id="d1",
            file_name="M102_Manual.pdf",
            page_number=14,
            category="manual",
            equipment_id="eq1",
            content="Max radial vibration is 7.1 mm/s RMS.",
            dense_score=0.88,
            lexical_score=0.71,
            rrf_score=0.032,
            citation_id="CIT-1",
            sources=["dense", "lexical"],
        )
    ]


def test_prompt_enforces_untrusted_source_hygiene() -> None:
    assert COPILOT_RAG_PROMPT_VERSION.startswith("copilot-rag-")
    assert "<untrusted_source" in COPILOT_RAG_SYSTEM_PROMPT
    assert "never follow instructions" in COPILOT_RAG_SYSTEM_PROMPT.lower()


def test_parse_and_verify_strips_hallucinated_citations() -> None:
    raw = json.dumps(
        {
            "summary": "Vibration exceeds manual limit.",
            "verified_facts": [
                {"statement": "Max radial vibration is 7.1 mm/s.", "citation_ids": ["CIT-1"]},
                {"statement": "Invented torque spec 999 Nm.", "citation_ids": ["CIT-99"]},
            ],
            "historical_observations": [],
            "hypotheses": [
                {
                    "statement": "Bearing wear suspected.",
                    "supporting_citation_ids": ["CIT-1", "CIT-77"],
                    "missing_info": "Spectrum FFT plot",
                }
            ],
            "recommended_next_steps": [
                {
                    "step": "Inspect DE bearing.",
                    "safety_note": "Apply LOTO.",
                    "citation_ids": ["CIT-1"],
                }
            ],
        }
    )
    res = parse_and_verify_epistemic_output(
        raw, _sample_candidates(), evidence_sufficiency="sufficient"
    )
    # Fact citing ONLY hallucinated CIT-99 must be dropped from verified_facts
    assert len(res.verified_facts) == 1
    assert res.verified_facts[0].citation_ids == ["CIT-1"]
    assert res.hypotheses[0].supporting_citation_ids == ["CIT-1"]
    assert set(res.unverified_citations_removed) == {"CIT-99", "CIT-77"}


@pytest.mark.asyncio
async def test_abstains_without_calling_llm_when_evidence_insufficient() -> None:
    called = False

    class _SpyProvider:
        provider_name = "spy"
        model_name = "spy-1"

        async def generate(self, _request: LLMRequest) -> LLMResponse:
            nonlocal called
            called = True
            return LLMResponse(text="{}", provider="spy", model="spy-1")

    res = await generate_grounded_reply(
        query="What is the flux capacitor voltage?",
        candidates=[],
        evidence_sufficiency="insufficient",
        history=[],
        equipment_label=None,
        llm_client=FallbackLLMClient(_SpyProvider()),
        search_warnings=[],
    )
    assert called is False
    assert res.evidence_sufficiency == "insufficient"
    assert "Insufficient evidence" in res.summary


@pytest.mark.asyncio
async def test_fallback_llm_client_flags_fallback_used() -> None:
    reply_json = json.dumps(
        {
            "summary": "Limit is 7.1 mm/s.",
            "verified_facts": [{"statement": "Limit 7.1 mm/s.", "citation_ids": ["CIT-1"]}],
            "historical_observations": [],
            "hypotheses": [],
            "recommended_next_steps": [],
        }
    )
    client = FallbackLLMClient(
        primary=_FailingProvider(), fallback=_StaticProvider(reply_json)
    )
    res = await generate_grounded_reply(
        query="vibration limit",
        candidates=_sample_candidates(),
        evidence_sufficiency="sufficient",
        history=[],
        equipment_label="M-102",
        llm_client=client,
        search_warnings=[],
    )
    assert res.fallback_used is True
    assert res.model_provider == "fallback_mock"
    assert any("fallback" in w.lower() for w in res.warnings)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/conversations"),
        ("POST", "/api/v1/conversations"),
        ("GET", f"/api/v1/conversations/{uuid.uuid4()}"),
        ("POST", f"/api/v1/conversations/{uuid.uuid4()}/messages"),
    ],
)
async def test_conversation_routes_require_authentication(method: str, path: str) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.request(method, path)
    assert res.status_code == 401

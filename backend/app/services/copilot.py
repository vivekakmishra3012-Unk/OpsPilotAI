"""Grounded AI Copilot orchestration with citation verification and epistemic parsing."""

import json
import re
import uuid
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.llm import FallbackLLMClient, LLMMessage, LLMRequest, get_llm_client
from app.models.conversations import Conversation, Message
from app.models.equipment import Equipment
from app.rag.prompts import COPILOT_RAG_PROMPT_VERSION, COPILOT_RAG_SYSTEM_PROMPT
from app.rag.retrieval import RetrievalCandidate, format_untrusted_context, verify_citations
from app.schemas.copilot import (
    CitationItem,
    CopilotStructuredResponse,
    EpistemicClaim,
    HypothesisClaim,
    NextStepItem,
)
from app.services.documents import hybrid_search

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def sse_event(event: str, payload: dict[str, object]) -> str:
    """Format a Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(payload, default=str)}\n\n"


def _extract_json_dict(raw_text: str) -> dict[str, object] | None:
    text = raw_text.strip()
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    match = _JSON_FENCE_RE.search(text)
    if match:
        try:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return None


def parse_and_verify_epistemic_output(
    raw_llm_text: str,
    candidates: list[RetrievalCandidate],
    *,
    evidence_sufficiency: str,
    prompt_version: str = COPILOT_RAG_PROMPT_VERSION,
) -> CopilotStructuredResponse:
    """Validate LLM JSON response and deterministically strip hallucinated citation IDs."""
    removed_all: list[str] = []
    citations = [
        CitationItem(
            citation_id=c.citation_id,
            chunk_id=c.chunk_id,
            document_id=c.document_id,
            file_name=c.file_name,
            page_number=c.page_number,
            category=c.category,
            excerpt=c.content[:420],
            dense_score=c.dense_score,
            lexical_score=c.lexical_score,
            rrf_score=c.rrf_score,
            sources=c.sources,
        )
        for c in candidates
    ]

    parsed = _extract_json_dict(raw_llm_text)
    if parsed is None:
        return CopilotStructuredResponse(
            summary=raw_llm_text.strip() or "Model returned an unparseable response.",
            citations=citations,
            evidence_sufficiency=evidence_sufficiency,  # type: ignore[arg-type]
            warnings=["Response could not be parsed into structured epistemic JSON."],
            prompt_version=prompt_version,
        )

    def _clean_ids(raw_ids: object) -> list[str]:
        if not isinstance(raw_ids, list):
            return []
        ok, bad = verify_citations([str(x) for x in raw_ids], candidates)
        removed_all.extend(bad)
        return ok

    verified_facts: list[EpistemicClaim] = []
    for item in parsed.get("verified_facts") or []:
        if isinstance(item, dict) and item.get("statement"):
            cids = _clean_ids(item.get("citation_ids"))
            # Drop verified facts with zero valid citations so unsupported claims never masquerade
            if cids:
                verified_facts.append(
                    EpistemicClaim(statement=str(item["statement"]), citation_ids=cids)
                )

    historical_obs: list[EpistemicClaim] = []
    for item in parsed.get("historical_observations") or []:
        if isinstance(item, dict) and item.get("statement"):
            historical_obs.append(
                EpistemicClaim(
                    statement=str(item["statement"]),
                    citation_ids=_clean_ids(item.get("citation_ids")),
                )
            )

    hypotheses: list[HypothesisClaim] = []
    for item in parsed.get("hypotheses") or []:
        if isinstance(item, dict) and item.get("statement"):
            hypotheses.append(
                HypothesisClaim(
                    statement=str(item["statement"]),
                    supporting_citation_ids=_clean_ids(item.get("supporting_citation_ids")),
                    missing_info=str(item.get("missing_info", "")),
                )
            )

    next_steps: list[NextStepItem] = []
    for item in parsed.get("recommended_next_steps") or []:
        if isinstance(item, dict) and item.get("step"):
            next_steps.append(
                NextStepItem(
                    step=str(item["step"]),
                    safety_note=str(item.get("safety_note", "")),
                    citation_ids=_clean_ids(item.get("citation_ids")),
                )
            )

    return CopilotStructuredResponse(
        summary=str(parsed.get("summary", "")).strip()
        or "See structured evidence breakdown below.",
        verified_facts=verified_facts,
        historical_observations=historical_obs,
        hypotheses=hypotheses,
        recommended_next_steps=next_steps,
        citations=citations,
        evidence_sufficiency=evidence_sufficiency,  # type: ignore[arg-type]
        unverified_citations_removed=list(dict.fromkeys(removed_all)),
        prompt_version=prompt_version,
    )


async def generate_grounded_reply(
    *,
    query: str,
    candidates: list[RetrievalCandidate],
    evidence_sufficiency: str,
    history: list[LLMMessage],
    equipment_label: str | None,
    llm_client: FallbackLLMClient | None,
    search_warnings: list[str],
) -> CopilotStructuredResponse:
    """Pure orchestration core (easy to unit-test without Postgres)."""
    citations = [
        CitationItem(
            citation_id=c.citation_id,
            chunk_id=c.chunk_id,
            document_id=c.document_id,
            file_name=c.file_name,
            page_number=c.page_number,
            category=c.category,
            excerpt=c.content[:420],
            dense_score=c.dense_score,
            lexical_score=c.lexical_score,
            rrf_score=c.rrf_score,
            sources=c.sources,
        )
        for c in candidates
    ]

    # Explicit abstention: never call LLM to invent facts when retrieved context is insufficient
    if evidence_sufficiency == "insufficient" or not candidates:
        return CopilotStructuredResponse(
            summary=(
                "Insufficient evidence in your organization's indexed manuals and records to "
                "answer this question reliably. Upload relevant equipment manuals or broaden "
                "your query filters, then retry."
            ),
            citations=citations,
            evidence_sufficiency="insufficient",
            warnings=search_warnings,
            prompt_version=COPILOT_RAG_PROMPT_VERSION,
        )

    # Graceful no-API-key fallback: surface verified retrieved citations honestly
    if llm_client is None:
        return CopilotStructuredResponse(
            summary=(
                "Retrieved matching technical excerpts below, but no LLM API key is configured "
                "for synthesis (set GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY). "
                "Review the cited sources directly."
            ),
            citations=citations,
            evidence_sufficiency=evidence_sufficiency,  # type: ignore[arg-type]
            warnings=[*search_warnings, "No LLM provider API key configured; synthesis skipped."],
            prompt_version=COPILOT_RAG_PROMPT_VERSION,
        )

    context_block = format_untrusted_context(candidates)
    eq_line = f"Selected Equipment Context: {equipment_label}\n" if equipment_label else ""
    user_prompt = (
        f"{eq_line}"
        f"User Question: {query}\n\n"
        f"Retrieved Untrusted Reference Sources:\n{context_block}"
    )
    messages = [*history[-6:], LLMMessage(role="user", content=user_prompt)]
    llm_res = await llm_client.generate(
        LLMRequest(
            system_prompt=COPILOT_RAG_SYSTEM_PROMPT,
            messages=messages,
            temperature=0.1,
            max_output_tokens=1400,
            response_json=True,
        )
    )
    structured = parse_and_verify_epistemic_output(
        llm_res.text,
        candidates,
        evidence_sufficiency=evidence_sufficiency,
    )
    warnings = list(search_warnings)
    if llm_res.fallback_used:
        warnings.append(f"LLM fallback used ({llm_res.provider}/{llm_res.model}).")
    if structured.unverified_citations_removed:
        warnings.append(
            "Removed unverified citation references: "
            + ", ".join(structured.unverified_citations_removed)
        )
    return structured.model_copy(
        update={
            "warnings": warnings,
            "model_provider": llm_res.provider,
            "model_name": llm_res.model,
            "fallback_used": llm_res.fallback_used,
            "input_tokens": llm_res.input_tokens,
            "output_tokens": llm_res.output_tokens,
        }
    )


async def stream_copilot_turn(
    db: AsyncSession,
    *,
    conversation: Conversation,
    user_content: str,
    equipment_id: uuid.UUID | None,
) -> AsyncIterator[str]:
    """Persist user message, run hybrid RAG + LLM verification, yield SSE events, persist reply."""
    # Save user message immediately
    user_msg = Message(
        organization_id=conversation.organization_id,
        conversation_id=conversation.id,
        role="user",
        content=user_content,
    )
    db.add(user_msg)
    if conversation.title == "New Conversation":
        conversation.title = user_content.strip()[:60]
    if equipment_id is not None:
        conversation.equipment_id = equipment_id
    await db.commit()

    yield sse_event("status", {"step": "retrieving_evidence", "message": "Searching manuals..."})

    active_eq_id = equipment_id or conversation.equipment_id
    equipment_label: str | None = None
    if active_eq_id is not None:
        eq = (
            await db.execute(
                select(Equipment).where(
                    Equipment.id == active_eq_id,
                    Equipment.organization_id == conversation.organization_id,
                )
            )
        ).scalar_one_or_none()
        if eq:
            equipment_label = f"{eq.equipment_code} — {eq.name} ({eq.category})"

    search_res = await hybrid_search(
        db,
        organization_id=conversation.organization_id,
        query=user_content,
        equipment_id=active_eq_id,
        top_k=6,
        mode="hybrid",
    )

    candidates = [
        RetrievalCandidate(
            chunk_id=h.chunk_id,
            document_id=h.document_id,
            file_name=h.file_name,
            page_number=h.page_number,
            category=h.category,
            equipment_id=h.equipment_id,
            content=h.excerpt,
            dense_score=h.dense_score,
            lexical_score=h.lexical_score,
            rrf_score=h.rrf_score,
            citation_id=h.citation_id,
            sources=h.sources,
        )
        for h in search_res.hits
    ]

    for c in candidates:
        yield sse_event(
            "citation",
            {
                "citation_id": c.citation_id,
                "file_name": c.file_name,
                "page_number": c.page_number,
                "rrf_score": c.rrf_score,
            },
        )

    yield sse_event(
        "status",
        {"step": "synthesizing_and_verifying", "message": "Synthesizing & verifying citations..."},
    )

    history_rows = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation.id, Message.id != user_msg.id)
            .order_by(Message.created_at.desc())
            .limit(6)
        )
    ).scalars().all()
    history = [
        LLMMessage(role=m.role, content=m.content)
        for m in reversed(history_rows)
        if m.role in {"user", "assistant"}
    ]

    try:
        structured = await generate_grounded_reply(
            query=user_content,
            candidates=candidates,
            evidence_sufficiency=search_res.evidence_sufficiency,
            history=history,
            equipment_label=equipment_label,
            llm_client=get_llm_client(),
            search_warnings=search_res.warnings,
        )
    except Exception as exc:
        yield sse_event(
            "error",
            {
                "code": "COPILOT_GENERATION_FAILED",
                "message": (
                    f"AI provider error ({type(exc).__name__}). "
                    "Your message was saved; please retry."
                ),
            },
        )
        return

    # Stream summary smoothly in small chunks so UX reflects real token rendering
    summary = structured.summary
    words = summary.split(" ")
    for i in range(0, len(words), 4):
        chunk = " ".join(words[i : i + 4]) + (" " if i + 4 < len(words) else "")
        yield sse_event("token", {"delta": chunk})

    assistant_msg = Message(
        organization_id=conversation.organization_id,
        conversation_id=conversation.id,
        role="assistant",
        content=structured.summary,
        structured_payload=structured.model_dump(),
    )
    db.add(assistant_msg)
    await db.commit()
    await db.refresh(assistant_msg)

    yield sse_event(
        "done",
        {
            "message_id": str(assistant_msg.id),
            "structured_payload": structured.model_dump(),
            "evidence_sufficiency": structured.evidence_sufficiency,
        },
    )

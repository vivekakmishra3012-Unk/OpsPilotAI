"""Pydantic v2 schemas for AI Copilot conversations, epistemic outputs, and citations."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class EpistemicClaim(BaseModel):
    statement: str
    citation_ids: list[str] = Field(default_factory=list)


class HypothesisClaim(BaseModel):
    statement: str
    supporting_citation_ids: list[str] = Field(default_factory=list)
    missing_info: str = ""


class NextStepItem(BaseModel):
    step: str
    safety_note: str = ""
    citation_ids: list[str] = Field(default_factory=list)


class CitationItem(BaseModel):
    citation_id: str
    chunk_id: str
    document_id: str
    file_name: str
    page_number: int | None
    category: str
    excerpt: str
    dense_score: float | None = None
    lexical_score: float | None = None
    rrf_score: float = 0.0
    sources: list[str] = Field(default_factory=list)


class CopilotStructuredResponse(BaseModel):
    summary: str
    verified_facts: list[EpistemicClaim] = Field(default_factory=list)
    historical_observations: list[EpistemicClaim] = Field(default_factory=list)
    hypotheses: list[HypothesisClaim] = Field(default_factory=list)
    recommended_next_steps: list[NextStepItem] = Field(default_factory=list)
    citations: list[CitationItem] = Field(default_factory=list)
    evidence_sufficiency: Literal["sufficient", "partial", "insufficient"] = "insufficient"
    unverified_citations_removed: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    prompt_version: str = ""
    model_provider: str | None = None
    model_name: str | None = None
    fallback_used: bool = False
    input_tokens: int = 0
    output_tokens: int = 0


class ConversationCreateRequest(BaseModel):
    title: str = Field(default="New Conversation", min_length=1, max_length=250)
    equipment_id: uuid.UUID | None = None


class ConversationUpdateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=250)


class MessageResponse(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    role: Literal["user", "assistant", "system"]
    content: str
    structured_payload: dict[str, object] | None = None
    created_at: datetime


class ConversationResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    user_id: uuid.UUID
    equipment_id: uuid.UUID | None
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(ConversationResponse):
    messages: list[MessageResponse] = Field(default_factory=list)


class ChatMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    equipment_id: uuid.UUID | None = None

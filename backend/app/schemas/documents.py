"""Pydantic schemas for Knowledge Base documents and hybrid RAG search."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

DocumentCategory = Literal["manual", "sop", "incident_report", "inspection", "spec_sheet", "other"]
IngestionStatus = Literal[
    "uploaded", "queued", "parsing", "chunking", "embedding", "indexed", "failed"
]


class DocumentVersionResponse(BaseModel):
    id: uuid.UUID
    version_number: int
    file_name: str
    file_ext: str
    mime_type: str
    file_size_bytes: int
    status: IngestionStatus
    error_message: str | None
    retry_count: int
    chunk_count: int
    embedding_model: str | None
    is_latest: bool
    indexed_at: datetime | None
    created_at: datetime


class DocumentResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    equipment_id: uuid.UUID | None
    title: str
    category: DocumentCategory
    latest_version_number: int
    data_origin: str
    latest_version: DocumentVersionResponse | None = None
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class DocumentSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    equipment_id: uuid.UUID | None = None
    category: DocumentCategory | None = None
    top_k: int = Field(default=6, ge=1, le=20)
    mode: Literal["hybrid", "dense", "lexical"] = "hybrid"


class SearchHitResponse(BaseModel):
    citation_id: str
    chunk_id: str
    document_id: str
    file_name: str
    page_number: int | None
    category: str
    equipment_id: str | None
    excerpt: str
    dense_score: float | None
    lexical_score: float | None
    rrf_score: float
    sources: list[str]


class DocumentSearchResponse(BaseModel):
    query: str
    mode: str
    evidence_sufficiency: Literal["sufficient", "partial", "insufficient"]
    warnings: list[str] = Field(default_factory=list)
    hits: list[SearchHitResponse] = Field(default_factory=list)

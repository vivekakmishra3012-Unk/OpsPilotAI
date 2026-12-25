"""Knowledge Base ingestion and tenant-isolated hybrid RAG search service."""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.integrations.storage import get_storage_backend
from app.integrations.vector import get_vector_repository
from app.models.documents import Document, DocumentChunkMetadata, DocumentVersion
from app.rag.chunker import chunk_segments
from app.rag.embeddings import get_embedding_provider
from app.rag.parser import parse_document
from app.rag.retrieval import (
    PassThroughReranker,
    RetrievalCandidate,
    assess_evidence_sufficiency,
    reciprocal_rank_fusion,
)
from app.schemas.documents import DocumentSearchResponse, SearchHitResponse

logger = logging.getLogger("opspilot.rag")


async def ingest_document_version(
    db: AsyncSession,
    doc: Document,
    version: DocumentVersion,
) -> DocumentVersion:
    """Run parse -> chunk -> embed -> Postgres + Qdrant upsert with status tracking."""
    settings = get_settings()
    storage = get_storage_backend()
    embedder = get_embedding_provider()

    try:
        version.status = "parsing"
        version.error_message = None
        await db.commit()

        raw_bytes = storage.get_bytes(version.storage_key)
        segments = parse_document(version.file_ext, raw_bytes)

        version.status = "chunking"
        await db.commit()

        chunks = chunk_segments(
            segments,
            document_title=doc.title,
            chunk_size_chars=settings.rag_chunk_size_chars,
            chunk_overlap_chars=settings.rag_chunk_overlap_chars,
            contextual_prefix=True,
        )
        if not chunks:
            raise RuntimeError("No indexable text chunks could be extracted.")

        version.status = "embedding"
        await db.commit()

        vectors = await embedder.embed_documents([c.content for c in chunks])

        # Clean any partial chunks from a previous retry
        existing_chunks = (
            await db.execute(
                select(DocumentChunkMetadata).where(
                    DocumentChunkMetadata.document_version_id == version.id
                )
            )
        ).scalars().all()
        for old in existing_chunks:
            await db.delete(old)
        await db.flush()

        qdrant_points: list[tuple[uuid.UUID, list[float], dict[str, object]]] = []
        for chunk, vec in zip(chunks, vectors, strict=True):
            point_id = uuid.uuid4()
            chunk_id = uuid.uuid4()
            db.add(
                DocumentChunkMetadata(
                    id=chunk_id,
                    organization_id=doc.organization_id,
                    document_id=doc.id,
                    document_version_id=version.id,
                    equipment_id=doc.equipment_id,
                    category=doc.category,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    section_heading=chunk.section_heading,
                    content=chunk.content,
                    content_hash=chunk.content_hash,
                    token_count=chunk.token_count,
                    is_latest_version=False,
                    qdrant_point_id=point_id,
                )
            )
            qdrant_points.append(
                (
                    point_id,
                    vec,
                    {
                        "organization_id": str(doc.organization_id),
                        "document_id": str(doc.id),
                        "document_version_id": str(version.id),
                        "equipment_id": str(doc.equipment_id) if doc.equipment_id else None,
                        "category": doc.category,
                        "is_latest_version": True,
                        "page_number": chunk.page_number,
                        "chunk_index": chunk.chunk_index,
                        "chunk_id": str(chunk_id),
                        "file_name": version.file_name,
                        "content_hash": chunk.content_hash,
                    },
                )
            )

        # Upsert to Qdrant (ensure collection dim matches active embedding model)
        vec_repo = get_vector_repository()
        vec_repo.ensure_collection()
        vec_repo.upsert_points(str(doc.organization_id), qdrant_points)

        # Atomically flip is_latest pointers in PostgreSQL
        await db.execute(
            update(DocumentVersion)
            .where(DocumentVersion.document_id == doc.id, DocumentVersion.id != version.id)
            .values(is_latest=False)
        )
        await db.execute(
            update(DocumentChunkMetadata)
            .where(
                DocumentChunkMetadata.document_id == doc.id,
                DocumentChunkMetadata.document_version_id != version.id,
            )
            .values(is_latest_version=False)
        )
        await db.execute(
            update(DocumentChunkMetadata)
            .where(DocumentChunkMetadata.document_version_id == version.id)
            .values(is_latest_version=True)
        )

        version.is_latest = True
        version.chunk_count = len(chunks)
        version.embedding_model = embedder.model_name
        version.status = "indexed"
        version.indexed_at = datetime.now(UTC)
        doc.latest_version_number = max(doc.latest_version_number, version.version_number)
        await db.commit()
        await db.refresh(version)
        return version

    except Exception as exc:
        logger.warning(
            "Document ingestion failed",
            extra={
                "extra_fields": {
                    "document_id": str(doc.id),
                    "version_id": str(version.id),
                    "error_type": type(exc).__name__,
                }
            },
        )
        await db.rollback()
        version_row = (
            await db.execute(select(DocumentVersion).where(DocumentVersion.id == version.id))
        ).scalar_one()
        version_row.status = "failed"
        version_row.error_message = f"{type(exc).__name__}: {exc}"[:1000]
        await db.commit()
        await db.refresh(version_row)
        return version_row


async def _lexical_search_pg(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    query: str,
    equipment_id: uuid.UUID | None,
    category: str | None,
    limit: int = 25,
) -> list[RetrievalCandidate]:
    """Tenant-filtered PostgreSQL FTS lexical retrieval backed by GIN search_tsv index."""
    tsq = func.websearch_to_tsquery("english", query)
    rank_expr = func.ts_rank_cd(DocumentChunkMetadata.search_tsv, tsq)

    stmt = (
        select(
            DocumentChunkMetadata,
            DocumentVersion.file_name,
            rank_expr.label("lex_score"),
        )
        .join(DocumentVersion, DocumentChunkMetadata.document_version_id == DocumentVersion.id)
        .where(
            DocumentChunkMetadata.organization_id == organization_id,
            DocumentChunkMetadata.is_latest_version.is_(True),
            DocumentChunkMetadata.search_tsv.op("@@")(tsq),
        )
        .order_by(text("lex_score DESC"))
        .limit(limit)
    )
    if equipment_id is not None:
        stmt = stmt.where(DocumentChunkMetadata.equipment_id == equipment_id)
    if category is not None:
        stmt = stmt.where(DocumentChunkMetadata.category == category)

    rows = (await db.execute(stmt)).all()
    return [
        RetrievalCandidate(
            chunk_id=str(chunk.id),
            document_id=str(chunk.document_id),
            file_name=file_name,
            page_number=chunk.page_number,
            category=chunk.category,
            equipment_id=str(chunk.equipment_id) if chunk.equipment_id else None,
            content=chunk.content,
            lexical_score=round(float(score), 5),
        )
        for chunk, file_name, score in rows
    ]


async def hybrid_search(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    query: str,
    equipment_id: uuid.UUID | None = None,
    category: str | None = None,
    top_k: int = 6,
    mode: str = "hybrid",
) -> DocumentSearchResponse:
    """Execute tenant-isolated hybrid retrieval with graceful Qdrant-outage fallback."""
    settings = get_settings()
    warnings: list[str] = []
    dense_hits: list[RetrievalCandidate] = []
    lexical_hits: list[RetrievalCandidate] = []

    if mode in {"hybrid", "dense"}:
        try:
            embedder = get_embedding_provider()
            q_vec = await embedder.embed_query(query)
            vec_repo = get_vector_repository()
            raw_hits = vec_repo.search(
                str(organization_id),
                q_vec,
                limit=25,
                equipment_id=str(equipment_id) if equipment_id else None,
                category=category,
                only_latest=True,
            )
            if raw_hits:
                chunk_ids = [
                    uuid.UUID(str(h.payload["chunk_id"]))
                    for h in raw_hits
                    if h.payload.get("chunk_id")
                ]
                chunk_rows = (
                    await db.execute(
                        select(DocumentChunkMetadata).where(
                            DocumentChunkMetadata.organization_id == organization_id,
                            DocumentChunkMetadata.id.in_(chunk_ids),
                        )
                    )
                ).scalars().all()
                by_id = {str(c.id): c for c in chunk_rows}
                for h in raw_hits:
                    cid = str(h.payload.get("chunk_id", ""))
                    row = by_id.get(cid)
                    if row is None:
                        continue
                    dense_hits.append(
                        RetrievalCandidate(
                            chunk_id=cid,
                            document_id=str(row.document_id),
                            file_name=str(h.payload.get("file_name", "document")),
                            page_number=row.page_number,
                            category=row.category,
                            equipment_id=str(row.equipment_id) if row.equipment_id else None,
                            content=row.content,
                            dense_score=round(h.score, 5),
                        )
                    )
        except Exception as exc:
            warnings.append(
                f"Vector search unavailable ({type(exc).__name__}); "
                "falling back to PostgreSQL lexical search."
            )

    if mode in {"hybrid", "lexical"} or (mode == "dense" and not dense_hits and warnings):
        try:
            lexical_hits = await _lexical_search_pg(
                db,
                organization_id=organization_id,
                query=query,
                equipment_id=equipment_id,
                category=category,
                limit=25,
            )
        except Exception as exc:
            warnings.append(f"Lexical search failed ({type(exc).__name__}).")

    fused = reciprocal_rank_fusion(dense_hits, lexical_hits, k=settings.rag_rrf_k)
    reranked = PassThroughReranker().rerank(query, fused, top_k=top_k)
    sufficiency = assess_evidence_sufficiency(
        reranked, min_rrf_score=settings.rag_min_evidence_score
    )

    return DocumentSearchResponse(
        query=query,
        mode=mode,
        evidence_sufficiency=sufficiency,
        warnings=warnings,
        hits=[
            SearchHitResponse(
                citation_id=c.citation_id,
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                file_name=c.file_name,
                page_number=c.page_number,
                category=c.category,
                equipment_id=c.equipment_id,
                excerpt=c.content[:420],
                dense_score=c.dense_score,
                lexical_score=c.lexical_score,
                rrf_score=c.rrf_score,
                sources=c.sources,
            )
            for c in reranked
        ],
    )

"""Knowledge Base document upload, management, deletion, and hybrid RAG search routes."""

import math
import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import OrgContext, get_org_context, require_roles
from app.core.config import get_settings
from app.core.rbac import RoleCode
from app.db.session import get_db_session
from app.integrations.storage import get_storage_backend
from app.integrations.vector import get_vector_repository
from app.models.documents import Document, DocumentVersion
from app.models.equipment import Equipment
from app.rag.validation import FileValidationError, validate_upload
from app.schemas.auth import MessageResponse
from app.schemas.documents import (
    DocumentCategory,
    DocumentListResponse,
    DocumentResponse,
    DocumentSearchRequest,
    DocumentSearchResponse,
    DocumentVersionResponse,
)
from app.services.auth import write_audit_log
from app.services.documents import hybrid_search, ingest_document_version

router = APIRouter(prefix="/documents", tags=["Knowledge Base & RAG"])


def _to_doc_response(doc: Document) -> DocumentResponse:
    latest = doc.versions[0] if doc.versions else None
    return DocumentResponse(
        id=doc.id,
        organization_id=doc.organization_id,
        equipment_id=doc.equipment_id,
        title=doc.title,
        category=doc.category,  # type: ignore[arg-type]
        latest_version_number=doc.latest_version_number,
        data_origin=doc.data_origin,
        latest_version=(
            DocumentVersionResponse(
                id=latest.id,
                version_number=latest.version_number,
                file_name=latest.file_name,
                file_ext=latest.file_ext,
                mime_type=latest.mime_type,
                file_size_bytes=latest.file_size_bytes,
                status=latest.status,  # type: ignore[arg-type]
                error_message=latest.error_message,
                retry_count=latest.retry_count,
                chunk_count=latest.chunk_count,
                embedding_model=latest.embedding_model,
                is_latest=latest.is_latest,
                indexed_at=latest.indexed_at,
                created_at=latest.created_at,
            )
            if latest
            else None
        ),
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.get("", response_model=DocumentListResponse, summary="List organization documents")
async def list_documents(
    equipment_id: uuid.UUID | None = Query(default=None),
    category: DocumentCategory | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> DocumentListResponse:
    filters = [
        Document.organization_id == ctx.organization.id,
        Document.deleted_at.is_(None),
    ]
    if equipment_id is not None:
        filters.append(Document.equipment_id == equipment_id)
    if category is not None:
        filters.append(Document.category == category)
    if q:
        filters.append(Document.title.ilike(f"%{q.strip()}%"))

    total = int(
        (await db.execute(select(func.count(Document.id)).where(*filters))).scalar_one()
    )
    stmt = (
        select(Document)
        .options(selectinload(Document.versions))
        .where(*filters)
        .order_by(Document.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    docs = (await db.execute(stmt)).scalars().all()
    return DocumentListResponse(
        items=[_to_doc_response(d) for d in docs],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)) if total else 1,
    )


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and ingest technical document (PDF/TXT/CSV/XLSX/DOCX)",
)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(..., min_length=2, max_length=300),
    category: DocumentCategory = Form(default="manual"),
    equipment_id: uuid.UUID | None = Form(default=None),
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER)),
    db: AsyncSession = Depends(get_db_session),
) -> DocumentResponse:
    settings = get_settings()
    content = await file.read()
    try:
        meta = validate_upload(
            file.filename or "upload.bin",
            content,
            max_size_bytes=settings.max_upload_size_bytes,
        )
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if equipment_id is not None:
        eq = (
            await db.execute(
                select(Equipment.id).where(
                    Equipment.id == equipment_id,
                    Equipment.organization_id == ctx.organization.id,
                )
            )
        ).scalar_one_or_none()
        if eq is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Associated equipment not found in this organization.",
            )

    storage = get_storage_backend()
    storage_key = storage.build_key(ctx.organization.id, meta.file_ext)
    storage.put_bytes(storage_key, content)

    doc = Document(
        organization_id=ctx.organization.id,
        equipment_id=equipment_id,
        title=title.strip(),
        category=category,
        latest_version_number=1,
        created_by=ctx.user.id,
    )
    db.add(doc)
    await db.flush()

    version = DocumentVersion(
        organization_id=ctx.organization.id,
        document_id=doc.id,
        version_number=1,
        file_name=meta.file_name,
        file_ext=meta.file_ext,
        mime_type=meta.mime_type,
        file_size_bytes=meta.size_bytes,
        file_sha256=meta.sha256,
        storage_key=storage_key,
        status="uploaded",
        uploaded_by=ctx.user.id,
    )
    db.add(version)
    await write_audit_log(
        db,
        action="document.uploaded",
        entity_type="document",
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        entity_id=doc.id,
        metadata={"file_name": meta.file_name, "category": category, "size": meta.size_bytes},
    )
    await db.commit()
    await db.refresh(doc)
    await db.refresh(version)

    # Execute ingestion pipeline (Celery async worker hook swaps in during Phase 7 scaling)
    await ingest_document_version(db, doc, version)

    reloaded = (
        await db.execute(
            select(Document).options(selectinload(Document.versions)).where(Document.id == doc.id)
        )
    ).scalar_one()
    return _to_doc_response(reloaded)


@router.post(
    "/{document_id}/retry",
    response_model=DocumentResponse,
    summary="Retry ingestion for latest document version",
)
async def retry_ingestion(
    document_id: uuid.UUID,
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER)),
    db: AsyncSession = Depends(get_db_session),
) -> DocumentResponse:
    doc = (
        await db.execute(
            select(Document)
            .options(selectinload(Document.versions))
            .where(
                Document.id == document_id,
                Document.organization_id == ctx.organization.id,
                Document.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if doc is None or not doc.versions:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    latest = doc.versions[0]
    latest.retry_count += 1
    await db.commit()
    await ingest_document_version(db, doc, latest)

    reloaded = (
        await db.execute(
            select(Document).options(selectinload(Document.versions)).where(Document.id == doc.id)
        )
    ).scalar_one()
    return _to_doc_response(reloaded)


@router.get("/{document_id}/download", summary="Download original document safely as attachment")
async def download_document(
    document_id: uuid.UUID,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> Response:
    doc = (
        await db.execute(
            select(Document)
            .options(selectinload(Document.versions))
            .where(
                Document.id == document_id,
                Document.organization_id == ctx.organization.id,
                Document.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if doc is None or not doc.versions:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    latest = doc.versions[0]
    data = get_storage_backend().get_bytes(latest.storage_key)
    return Response(
        content=data,
        media_type=latest.mime_type,
        headers={"Content-Disposition": f'attachment; filename="{latest.file_name}"'},
    )


@router.delete(
    "/{document_id}",
    response_model=MessageResponse,
    summary="Delete document, Qdrant vectors, and stored file",
)
async def delete_document(
    document_id: uuid.UUID,
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN, RoleCode.MAINTENANCE_ENGINEER)),
    db: AsyncSession = Depends(get_db_session),
) -> MessageResponse:
    doc = (
        await db.execute(
            select(Document)
            .options(selectinload(Document.versions))
            .where(
                Document.id == document_id,
                Document.organization_id == ctx.organization.id,
                Document.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    # Clean vector records first (tenant-scoped)
    try:
        get_vector_repository().delete_document_vectors(str(ctx.organization.id), str(doc.id))
    except Exception:
        # Proceed with Postgres deletion; reconciliation job cleans orphans if Qdrant offline
        pass

    storage = get_storage_backend()
    for v in doc.versions:
        try:
            storage.delete(v.storage_key)
        except Exception:
            pass

    title = doc.title
    await write_audit_log(
        db,
        action="document.deleted",
        entity_type="document",
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        entity_id=doc.id,
        metadata={"title": title},
    )
    await db.delete(doc)
    await db.commit()
    return MessageResponse(message=f"Document '{title}' and associated records deleted.")


@router.post(
    "/search",
    response_model=DocumentSearchResponse,
    summary="Hybrid RAG search (Qdrant dense + Postgres FTS + RRF)",
)
async def search_documents(
    body: DocumentSearchRequest,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> DocumentSearchResponse:
    return await hybrid_search(
        db,
        organization_id=ctx.organization.id,
        query=body.query,
        equipment_id=body.equipment_id,
        category=body.category,
        top_k=body.top_k,
        mode=body.mode,
    )

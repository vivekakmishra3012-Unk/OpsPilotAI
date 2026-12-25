"""AI Copilot persistent conversation & SSE streaming REST endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import OrgContext, get_org_context
from app.core.rbac import RoleCode
from app.db.session import get_db_session
from app.models.conversations import Conversation
from app.schemas.auth import MessageResponse as GenericMessageResponse
from app.schemas.copilot import (
    ChatMessageRequest,
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationResponse,
    ConversationUpdateRequest,
    MessageResponse,
)
from app.services.copilot import stream_copilot_turn

router = APIRouter(prefix="/conversations", tags=["AI Copilot"])


async def _get_accessible_conversation(
    db: AsyncSession,
    ctx: OrgContext,
    conv_id: uuid.UUID,
    *,
    include_messages: bool = False,
) -> Conversation:
    stmt = select(Conversation).where(
        Conversation.id == conv_id,
        Conversation.organization_id == ctx.organization.id,
    )
    if ctx.role_code != RoleCode.ORG_ADMIN.value:
        stmt = stmt.where(Conversation.user_id == ctx.user.id)
    if include_messages:
        stmt = stmt.options(selectinload(Conversation.messages))
    conv = (await db.execute(stmt)).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return conv


@router.get("", response_model=list[ConversationResponse], summary="List user conversations")
async def list_conversations(
    limit: int = Query(default=30, ge=1, le=100),
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> list[ConversationResponse]:
    stmt = (
        select(Conversation)
        .where(
            Conversation.organization_id == ctx.organization.id,
            Conversation.user_id == ctx.user.id,
        )
        .order_by(desc(Conversation.updated_at))
        .limit(limit)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [
        ConversationResponse(
            id=c.id,
            organization_id=c.organization_id,
            user_id=c.user_id,
            equipment_id=c.equipment_id,
            title=c.title,
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in rows
    ]


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new AI Copilot conversation",
)
async def create_conversation(
    body: ConversationCreateRequest,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> ConversationResponse:
    conv = Conversation(
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        equipment_id=body.equipment_id,
        title=body.title.strip(),
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return ConversationResponse(
        id=conv.id,
        organization_id=conv.organization_id,
        user_id=conv.user_id,
        equipment_id=conv.equipment_id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Get conversation and persisted message history",
)
async def get_conversation(
    conversation_id: uuid.UUID,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> ConversationDetailResponse:
    conv = await _get_accessible_conversation(db, ctx, conversation_id, include_messages=True)
    return ConversationDetailResponse(
        id=conv.id,
        organization_id=conv.organization_id,
        user_id=conv.user_id,
        equipment_id=conv.equipment_id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[
            MessageResponse(
                id=m.id,
                conversation_id=m.conversation_id,
                role=m.role,  # type: ignore[arg-type]
                content=m.content,
                structured_payload=m.structured_payload,
                created_at=m.created_at,
            )
            for m in conv.messages
        ],
    )


@router.patch(
    "/{conversation_id}",
    response_model=ConversationResponse,
    summary="Rename conversation",
)
async def rename_conversation(
    conversation_id: uuid.UUID,
    body: ConversationUpdateRequest,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> ConversationResponse:
    conv = await _get_accessible_conversation(db, ctx, conversation_id)
    conv.title = body.title.strip()
    await db.commit()
    await db.refresh(conv)
    return ConversationResponse(
        id=conv.id,
        organization_id=conv.organization_id,
        user_id=conv.user_id,
        equipment_id=conv.equipment_id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.delete(
    "/{conversation_id}",
    response_model=GenericMessageResponse,
    summary="Delete conversation and messages",
)
async def delete_conversation(
    conversation_id: uuid.UUID,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> GenericMessageResponse:
    conv = await _get_accessible_conversation(db, ctx, conversation_id)
    await db.delete(conv)
    await db.commit()
    return GenericMessageResponse(message="Conversation deleted.")


@router.post(
    "/{conversation_id}/messages",
    summary="Send message and stream grounded SSE Copilot response",
)
async def send_message_sse(
    conversation_id: uuid.UUID,
    body: ChatMessageRequest,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> StreamingResponse:
    conv = await _get_accessible_conversation(db, ctx, conversation_id)
    return StreamingResponse(
        stream_copilot_turn(
            db,
            conversation=conv,
            user_content=body.content.strip(),
            equipment_id=body.equipment_id,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

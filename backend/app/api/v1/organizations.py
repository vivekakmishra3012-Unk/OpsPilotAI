"""Organization, invitation, member RBAC, and audit log endpoints."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import OrgContext, get_current_user, get_org_context, require_roles
from app.core.config import get_settings
from app.core.rbac import RoleCode
from app.core.security import generate_opaque_token, hash_token
from app.db.session import get_db_session
from app.models.identity import (
    AuditLog,
    Invitation,
    Organization,
    OrganizationMember,
    User,
)
from app.schemas.auth import (
    AcceptInvitationRequest,
    AuditLogResponse,
    InvitationCreateRequest,
    InvitationResponse,
    MemberResponse,
    MemberUpdateRequest,
    MessageResponse,
    OrganizationCreateRequest,
    OrganizationResponse,
    OrganizationUpdateRequest,
)
from app.services.auth import (
    count_active_admins,
    create_unique_slug,
    get_role_by_code,
    write_audit_log,
)

router = APIRouter(prefix="/organizations", tags=["Organizations & RBAC"])


@router.post(
    "",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new organization (creator becomes org_admin)",
)
async def create_organization(
    body: OrganizationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> OrganizationResponse:
    admin_role = await get_role_by_code(db, RoleCode.ORG_ADMIN.value)
    slug = await create_unique_slug(db, body.name)
    org = Organization(
        name=body.name.strip(),
        slug=slug,
        industry=body.industry,
        timezone=body.timezone,
    )
    db.add(org)
    await db.flush()
    db.add(
        OrganizationMember(
            organization_id=org.id,
            user_id=current_user.id,
            role_id=admin_role.id,
        )
    )
    await write_audit_log(
        db,
        action="organization.created",
        entity_type="organization",
        organization_id=org.id,
        actor_user_id=current_user.id,
        entity_id=org.id,
        metadata={"name": org.name, "slug": org.slug},
    )
    await db.commit()
    await db.refresh(org)
    return OrganizationResponse.model_validate(org)


@router.get("/current", response_model=OrganizationResponse, summary="Get active organization")
async def get_current_org(ctx: OrgContext = Depends(get_org_context)) -> OrganizationResponse:
    return OrganizationResponse.model_validate(ctx.organization)


@router.patch(
    "/current",
    response_model=OrganizationResponse,
    summary="Update organization settings (org_admin only)",
)
async def update_current_org(
    body: OrganizationUpdateRequest,
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN)),
    db: AsyncSession = Depends(get_db_session),
) -> OrganizationResponse:
    org = ctx.organization
    changes: dict[str, object] = {}
    if body.name is not None:
        org.name = body.name.strip()
        changes["name"] = org.name
    if body.industry is not None:
        org.industry = body.industry
        changes["industry"] = org.industry
    if body.timezone is not None:
        org.timezone = body.timezone
        changes["timezone"] = org.timezone

    if changes:
        await write_audit_log(
            db,
            action="organization.updated",
            entity_type="organization",
            organization_id=org.id,
            actor_user_id=ctx.user.id,
            entity_id=org.id,
            metadata=changes,
        )
    await db.commit()
    await db.refresh(org)
    return OrganizationResponse.model_validate(org)


@router.get(
    "/current/members",
    response_model=list[MemberResponse],
    summary="List organization members & roles",
)
async def list_members(
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db_session),
) -> list[MemberResponse]:
    stmt = (
        select(OrganizationMember)
        .options(selectinload(OrganizationMember.user), selectinload(OrganizationMember.role))
        .where(OrganizationMember.organization_id == ctx.organization.id)
        .order_by(OrganizationMember.joined_at.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [
        MemberResponse(
            member_id=m.id,
            user_id=m.user.id,
            email=m.user.email,
            full_name=m.user.full_name,
            role_code=m.role.code,
            role_name=m.role.name,
            is_active=m.is_active,
            joined_at=m.joined_at,
        )
        for m in rows
    ]


@router.post(
    "/current/invitations",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create organization member invitation (org_admin only)",
)
async def create_invitation(
    body: InvitationCreateRequest,
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN)),
    db: AsyncSession = Depends(get_db_session),
) -> InvitationResponse:
    role = await get_role_by_code(db, body.role_code.value)
    raw_token = generate_opaque_token(32)
    invite = Invitation(
        organization_id=ctx.organization.id,
        email=body.email,
        role_id=role.id,
        token_hash=hash_token(raw_token),
        invited_by=ctx.user.id,
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    db.add(invite)
    await db.flush()
    await write_audit_log(
        db,
        action="organization.invitation_created",
        entity_type="invitation",
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        entity_id=invite.id,
        metadata={"email": body.email, "role_code": role.code},
    )
    await db.commit()
    await db.refresh(invite)

    settings = get_settings()
    return InvitationResponse(
        id=invite.id,
        organization_id=invite.organization_id,
        email=invite.email,
        role_code=role.code,
        expires_at=invite.expires_at,
        accepted_at=invite.accepted_at,
        dev_invite_token=None if settings.is_production else raw_token,
    )


@router.post(
    "/invitations/accept",
    response_model=MessageResponse,
    summary="Accept an organization invitation",
)
async def accept_invitation(
    body: AcceptInvitationRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> MessageResponse:
    token_digest = hash_token(body.token)
    now = datetime.now(UTC)
    invite = (
        await db.execute(select(Invitation).where(Invitation.token_hash == token_digest))
    ).scalar_one_or_none()
    if invite is None or invite.accepted_at is not None or invite.expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired invitation token.",
        )
    if invite.email.lower() != current_user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This invitation was issued for a different email address.",
        )

    existing = (
        await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == invite.organization_id,
                OrganizationMember.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        existing.is_active = True
        existing.role_id = invite.role_id
    else:
        db.add(
            OrganizationMember(
                organization_id=invite.organization_id,
                user_id=current_user.id,
                role_id=invite.role_id,
            )
        )

    invite.accepted_at = now
    await write_audit_log(
        db,
        action="organization.invitation_accepted",
        entity_type="invitation",
        organization_id=invite.organization_id,
        actor_user_id=current_user.id,
        entity_id=invite.id,
    )
    await db.commit()
    return MessageResponse(message="Invitation accepted. Organization added to your account.")


@router.patch(
    "/current/members/{member_id}",
    response_model=MemberResponse,
    summary="Update member role or active status (guards last active org_admin)",
)
async def update_member(
    member_id: uuid.UUID,
    body: MemberUpdateRequest,
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN)),
    db: AsyncSession = Depends(get_db_session),
) -> MemberResponse:
    stmt = (
        select(OrganizationMember)
        .options(selectinload(OrganizationMember.user), selectinload(OrganizationMember.role))
        .where(
            OrganizationMember.id == member_id,
            OrganizationMember.organization_id == ctx.organization.id,
        )
    )
    member = (await db.execute(stmt)).scalar_one_or_none()
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")

    was_admin = member.role.code == RoleCode.ORG_ADMIN.value and member.is_active
    demoting = body.role_code is not None and body.role_code != RoleCode.ORG_ADMIN
    deactivating = body.is_active is False

    if was_admin and (demoting or deactivating):
        if await count_active_admins(db, ctx.organization.id) <= 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot demote or deactivate the last active organization administrator.",
            )

    if body.role_code is not None:
        new_role = await get_role_by_code(db, body.role_code.value)
        member.role_id = new_role.id
        member.role = new_role
    if body.is_active is not None:
        member.is_active = body.is_active

    await write_audit_log(
        db,
        action="organization.member_updated",
        entity_type="organization_member",
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        entity_id=member.id,
        metadata={"role_code": member.role.code, "is_active": member.is_active},
    )
    await db.commit()
    return MemberResponse(
        member_id=member.id,
        user_id=member.user.id,
        email=member.user.email,
        full_name=member.user.full_name,
        role_code=member.role.code,
        role_name=member.role.name,
        is_active=member.is_active,
        joined_at=member.joined_at,
    )


@router.get(
    "/current/audit-logs",
    response_model=list[AuditLogResponse],
    summary="List recent organization audit logs (org_admin / plant_manager)",
)
async def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=100),
    ctx: OrgContext = Depends(require_roles(RoleCode.ORG_ADMIN, RoleCode.PLANT_MANAGER)),
    db: AsyncSession = Depends(get_db_session),
) -> list[AuditLogResponse]:
    stmt = (
        select(AuditLog)
        .where(AuditLog.organization_id == ctx.organization.id)
        .order_by(desc(AuditLog.created_at))
        .limit(limit)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [
        AuditLogResponse(
            id=r.id,
            organization_id=r.organization_id,
            actor_user_id=r.actor_user_id,
            action=r.action,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            request_id=r.request_id,
            metadata=r.meta,
            created_at=r.created_at,
        )
        for r in rows
    ]

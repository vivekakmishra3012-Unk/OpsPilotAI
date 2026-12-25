"""Business logic for authentication, sessions, organizations, invitations, and audit logs."""

import re
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.logging import request_id_ctx
from app.core.rbac import RoleCode
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from app.models.identity import (
    AuditLog,
    Organization,
    OrganizationMember,
    PasswordResetToken,
    RefreshSession,
    Role,
    User,
)
from app.schemas.auth import MembershipSummary, UserMeResponse


def slugify_org_name(name: str) -> str:
    """Create a safe URL slug base from an organization display name."""
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return base[:80] or "org"


async def write_audit_log(
    db: AsyncSession,
    *,
    action: str,
    entity_type: str,
    organization_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    entity_id: uuid.UUID | None = None,
    metadata: dict[str, object] | None = None,
    ip_address: str | None = None,
) -> None:
    """Append an immutable audit log record inside the current transaction."""
    db.add(
        AuditLog(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            request_id=request_id_ctx.get(),
            meta=metadata or {},
            ip_address=ip_address,
        )
    )


async def get_role_by_code(db: AsyncSession, role_code: str) -> Role:
    stmt = select(Role).where(Role.code == role_code)
    role = (await db.execute(stmt)).scalar_one_or_none()
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"System role '{role_code}' is not seeded. Run database migrations.",
        )
    return role


async def build_user_me(db: AsyncSession, user: User) -> UserMeResponse:
    """Build user profile response including active org memberships & roles."""
    stmt = (
        select(OrganizationMember)
        .options(
            selectinload(OrganizationMember.organization),
            selectinload(OrganizationMember.role),
        )
        .where(
            OrganizationMember.user_id == user.id,
            OrganizationMember.is_active.is_(True),
        )
        .order_by(OrganizationMember.joined_at.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    memberships = [
        MembershipSummary(
            organization_id=m.organization.id,
            organization_name=m.organization.name,
            organization_slug=m.organization.slug,
            role_code=m.role.code,
            role_name=m.role.name,
            permissions=list(m.role.permissions or []),
            is_demo=m.organization.is_demo,
        )
        for m in rows
        if m.organization.is_active
    ]
    return UserMeResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_email_verified=user.is_email_verified,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        memberships=memberships,
    )


async def create_unique_slug(db: AsyncSession, name: str) -> str:
    base = slugify_org_name(name)
    candidate = base
    exists = (
        await db.execute(select(Organization.id).where(Organization.slug == candidate))
    ).scalar_one_or_none()
    if exists is None:
        return candidate
    suffix = uuid.uuid4().hex[:6]
    return f"{base[:72]}-{suffix}"


async def create_refresh_session(
    db: AsyncSession,
    user: User,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> str:
    """Create a hashed refresh session in DB and return the raw opaque token."""
    settings = get_settings()
    raw_token = generate_opaque_token(32)
    session = RefreshSession(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days),
        user_agent=user_agent[:512] if user_agent else None,
        ip_address=ip_address,
    )
    db.add(session)
    return raw_token


async def register_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    full_name: str,
    organization_name: str | None = None,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, str, int, str]:
    """Register a user, optionally creating their initial organization as org_admin."""
    existing = (await db.execute(select(User.id).where(User.email == email))).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        last_login_at=datetime.now(UTC),
    )
    db.add(user)
    await db.flush()

    created_org_id: uuid.UUID | None = None
    if organization_name:
        admin_role = await get_role_by_code(db, RoleCode.ORG_ADMIN.value)
        slug = await create_unique_slug(db, organization_name)
        org = Organization(name=organization_name.strip(), slug=slug)
        db.add(org)
        await db.flush()
        db.add(
            OrganizationMember(
                organization_id=org.id,
                user_id=user.id,
                role_id=admin_role.id,
            )
        )
        created_org_id = org.id
        await write_audit_log(
            db,
            action="organization.created",
            entity_type="organization",
            organization_id=org.id,
            actor_user_id=user.id,
            entity_id=org.id,
            metadata={"name": org.name, "slug": org.slug},
            ip_address=ip_address,
        )

    refresh_token = await create_refresh_session(
        db, user, user_agent=user_agent, ip_address=ip_address
    )
    await write_audit_log(
        db,
        action="auth.registered",
        entity_type="user",
        organization_id=created_org_id,
        actor_user_id=user.id,
        entity_id=user.id,
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(user)

    access_token, expires_in = create_access_token(user.id, user.email)
    return user, access_token, expires_in, refresh_token


async def authenticate_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, str, int, str]:
    """Authenticate credentials and mint access + refresh tokens."""
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = datetime.now(UTC)

    refresh_token = await create_refresh_session(
        db, user, user_agent=user_agent, ip_address=ip_address
    )
    await write_audit_log(
        db,
        action="auth.login",
        entity_type="user",
        actor_user_id=user.id,
        entity_id=user.id,
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(user)

    access_token, expires_in = create_access_token(user.id, user.email)
    return user, access_token, expires_in, refresh_token


async def rotate_refresh_session(
    db: AsyncSession,
    raw_refresh_token: str,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, str, int, str]:
    """Rotate refresh token; detect reuse of revoked tokens and kill all user sessions."""
    token_digest = hash_token(raw_refresh_token)
    session = (
        await db.execute(select(RefreshSession).where(RefreshSession.token_hash == token_digest))
    ).scalar_one_or_none()
    now = datetime.now(UTC)

    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh session.",
        )

    if session.revoked_at is not None:
        # Refresh token reuse detected -> revoke every active session for this user
        await db.execute(
            update(RefreshSession)
            .where(RefreshSession.user_id == session.user_id, RefreshSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await write_audit_log(
            db,
            action="auth.refresh_reuse_detected",
            entity_type="user",
            actor_user_id=session.user_id,
            entity_id=session.user_id,
            ip_address=ip_address,
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token was already used. All sessions revoked for security.",
        )

    if session.expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session expired. Please sign in again.",
        )

    user = (await db.execute(select(User).where(User.id == session.user_id))).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive.",
        )

    session.revoked_at = now
    new_refresh = await create_refresh_session(
        db, user, user_agent=user_agent, ip_address=ip_address
    )
    await db.commit()

    access_token, expires_in = create_access_token(user.id, user.email)
    return user, access_token, expires_in, new_refresh


async def revoke_refresh_session(db: AsyncSession, raw_refresh_token: str | None) -> None:
    if not raw_refresh_token:
        return
    token_digest = hash_token(raw_refresh_token)
    await db.execute(
        update(RefreshSession)
        .where(RefreshSession.token_hash == token_digest, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()


async def create_password_reset(db: AsyncSession, email: str) -> str | None:
    """Create a 30-minute single-use password reset token (returns raw token if user exists)."""
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or not user.is_active:
        return None
    raw_token = generate_opaque_token(32)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )
    )
    await db.commit()
    return raw_token


async def confirm_password_reset(db: AsyncSession, token: str, new_password: str) -> None:
    token_digest = hash_token(token)
    now = datetime.now(UTC)
    row = (
        await db.execute(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == token_digest)
        )
    ).scalar_one_or_none()
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token.",
        )

    user = (await db.execute(select(User).where(User.id == row.user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token.")

    user.password_hash = hash_password(new_password)
    row.used_at = now
    # Revoke all existing sessions after password change
    await db.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await write_audit_log(
        db,
        action="auth.password_reset_completed",
        entity_type="user",
        actor_user_id=user.id,
        entity_id=user.id,
    )
    await db.commit()


async def count_active_admins(db: AsyncSession, org_id: uuid.UUID) -> int:
    stmt = (
        select(func.count(OrganizationMember.id))
        .join(Role, OrganizationMember.role_id == Role.id)
        .where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.is_active.is_(True),
            Role.code == RoleCode.ORG_ADMIN.value,
        )
    )
    return int((await db.execute(stmt)).scalar_one())

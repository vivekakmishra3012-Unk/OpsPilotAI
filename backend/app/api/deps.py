"""FastAPI security dependencies: JWT auth, tenant org context, and RBAC enforcement."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.rbac import RoleCode, has_permission
from app.core.security import decode_access_token
from app.db.session import get_db_session
from app.models.identity import Organization, OrganizationMember, User

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class OrgContext:
    """Verified active organization membership context for the current request."""

    user: User
    organization: Organization
    member: OrganizationMember
    role_code: str
    permissions: frozenset[str]


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db_session),
) -> User:
    """Validate Bearer JWT and return active User from PostgreSQL."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    stmt = select(User).where(User.id == user_id)
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or no longer exists.",
        )
    return user


async def get_org_context(
    x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> OrgContext:
    """Resolve and verify active organization membership from X-Organization-Id header."""
    if not x_organization_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-Organization-Id header is required for organization-scoped endpoints.",
        )
    try:
        org_id = uuid.UUID(x_organization_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-Organization-Id must be a valid UUID.",
        ) from exc

    stmt = (
        select(OrganizationMember)
        .options(
            selectinload(OrganizationMember.organization),
            selectinload(OrganizationMember.role),
        )
        .where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.user_id == current_user.id,
            OrganizationMember.is_active.is_(True),
        )
    )
    member = (await db.execute(stmt)).scalar_one_or_none()
    if member is None or not member.organization.is_active:
        # Return 403 without leaking whether the org exists for another tenant
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have active access to this organization.",
        )

    return OrgContext(
        user=current_user,
        organization=member.organization,
        member=member,
        role_code=member.role.code,
        permissions=frozenset(member.role.permissions or []),
    )


def require_roles(*allowed_roles: RoleCode) -> Callable[..., OrgContext]:
    """Dependency factory restricting endpoint access to specified org roles."""
    allowed = {r.value for r in allowed_roles}

    async def _guard(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        if ctx.role_code not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions for this operation.",
            )
        return ctx

    return _guard


def require_permission(permission: str) -> Callable[..., OrgContext]:
    """Dependency factory checking canonical permission string on active role."""

    async def _guard(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        if permission not in ctx.permissions and not has_permission(ctx.role_code, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission}.",
            )
        return ctx

    return _guard

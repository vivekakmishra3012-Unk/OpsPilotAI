"""Authentication and current user profile REST endpoints."""

import logging

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.db.session import get_db_session
from app.models.identity import User
from app.schemas.auth import (
    LoginRequest,
    MessageResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RegisterRequest,
    TokenResponse,
    UserMeResponse,
    UserUpdateRequest,
)
from app.services.auth import (
    authenticate_user,
    build_user_me,
    confirm_password_reset,
    create_password_reset,
    register_user,
    revoke_refresh_session,
    rotate_refresh_session,
)

logger = logging.getLogger("opspilot.auth")
router = APIRouter(tags=["Authentication & Profile"])

REFRESH_COOKIE_NAME = "opspilot_refresh"


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        max_age=settings.refresh_token_expire_days * 86400,
        path=f"{settings.api_v1_prefix}/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=f"{settings.api_v1_prefix}/auth",
    )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post(
    "/auth/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register account and optional initial organization",
)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    user, access_token, expires_in, refresh_token = await register_user(
        db,
        email=body.email,
        password=body.password,
        full_name=body.full_name,
        organization_name=body.organization_name,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
    )
    _set_refresh_cookie(response, refresh_token)
    user_me = await build_user_me(db, user)
    return TokenResponse(access_token=access_token, expires_in=expires_in, user=user_me)


@router.post("/auth/login", response_model=TokenResponse, summary="Sign in with email & password")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    user, access_token, expires_in, refresh_token = await authenticate_user(
        db,
        email=body.email,
        password=body.password,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
    )
    _set_refresh_cookie(response, refresh_token)
    user_me = await build_user_me(db, user)
    return TokenResponse(access_token=access_token, expires_in=expires_in, user=user_me)


@router.post("/auth/refresh", response_model=TokenResponse, summary="Rotate refresh token")
async def refresh(
    request: Request,
    response: Response,
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    if not refresh_cookie:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh session cookie.",
        )
    user, access_token, expires_in, new_refresh = await rotate_refresh_session(
        db,
        refresh_cookie,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
    )
    _set_refresh_cookie(response, new_refresh)
    user_me = await build_user_me(db, user)
    return TokenResponse(access_token=access_token, expires_in=expires_in, user=user_me)


@router.post("/auth/logout", response_model=MessageResponse, summary="Revoke current session")
async def logout(
    response: Response,
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: AsyncSession = Depends(get_db_session),
) -> MessageResponse:
    await revoke_refresh_session(db, refresh_cookie)
    _clear_refresh_cookie(response)
    return MessageResponse(message="Signed out successfully.")


@router.post(
    "/auth/password-reset/request",
    response_model=MessageResponse,
    summary="Request single-use password reset token",
)
async def request_password_reset(
    body: PasswordResetRequest,
    db: AsyncSession = Depends(get_db_session),
) -> MessageResponse:
    settings = get_settings()
    raw_token = await create_password_reset(db, body.email)
    if raw_token and not settings.is_production:
        logger.info(
            "DEV password reset token issued",
            extra={
                "extra_fields": {"email": body.email, "dev_reset_hint": "check console adapter"}
            },
        )
    # Always return generic 200 to prevent account enumeration
    return MessageResponse(
        message="If an account matches that email, password reset instructions have been issued."
    )


@router.post(
    "/auth/password-reset/confirm",
    response_model=MessageResponse,
    summary="Confirm password reset using single-use token",
)
async def confirm_reset(
    body: PasswordResetConfirmRequest,
    db: AsyncSession = Depends(get_db_session),
) -> MessageResponse:
    await confirm_password_reset(db, body.token, body.new_password)
    return MessageResponse(message="Password updated. Please sign in with your new password.")


@router.get("/users/me", response_model=UserMeResponse, summary="Get authenticated user profile")
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> UserMeResponse:
    return await build_user_me(db, current_user)


@router.patch("/users/me", response_model=UserMeResponse, summary="Update profile or password")
async def update_me(
    body: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> UserMeResponse:
    if body.full_name is not None:
        current_user.full_name = body.full_name.strip()

    if body.new_password is not None:
        if not body.current_password or not verify_password(
            body.current_password, current_user.password_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is required and must match.",
            )
        current_user.password_hash = hash_password(body.new_password)

    await db.commit()
    await db.refresh(current_user)
    return await build_user_me(db, current_user)

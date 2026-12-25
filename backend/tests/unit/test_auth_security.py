"""Unit and security contract tests for auth, JWT, Argon2id, RBAC, and protected routes."""

import uuid
from datetime import timedelta

import httpx
import jwt
import pytest

from app.core.rbac import ROLE_SEED_DEFINITIONS, RoleCode, has_permission
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.main import app
from app.services.auth import slugify_org_name


def test_argon2id_hash_and_verify() -> None:
    pw = "IndustrialPlant!2026"
    h1 = hash_password(pw)
    h2 = hash_password(pw)
    assert h1 != h2  # Random salt per hash
    assert h1.startswith("$argon2id$")
    assert verify_password(pw, h1) is True
    assert verify_password("wrong-password", h1) is False
    assert verify_password(pw, "not-a-valid-hash") is False


def test_opaque_token_hash_is_deterministic_and_unique() -> None:
    t1 = generate_opaque_token(32)
    t2 = generate_opaque_token(32)
    assert t1 != t2
    assert len(hash_token(t1)) == 64
    assert hash_token(t1) == hash_token(t1)
    assert hash_token(t1) != hash_token(t2)


def test_jwt_create_and_decode_valid() -> None:
    uid = uuid.uuid4()
    token, ttl = create_access_token(uid, "engineer@plant.io")
    assert ttl > 0
    payload = decode_access_token(token)
    assert payload["sub"] == str(uid)
    assert payload["email"] == "engineer@plant.io"
    assert payload["type"] == "access"


def test_jwt_expired_and_tampered_rejected() -> None:
    uid = uuid.uuid4()
    expired, _ = create_access_token(uid, "eng@plant.io", expires_delta=timedelta(seconds=-5))
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired)

    valid, _ = create_access_token(uid, "eng@plant.io")
    tampered = valid[:-2] + ("AA" if valid[-2:] != "AA" else "BB")
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(tampered)


def test_rbac_permission_boundaries() -> None:
    codes = {str(r["code"]) for r in ROLE_SEED_DEFINITIONS}
    assert codes == {
        RoleCode.ORG_ADMIN.value,
        RoleCode.MAINTENANCE_ENGINEER.value,
        RoleCode.MAINTENANCE_TECHNICIAN.value,
        RoleCode.PLANT_MANAGER.value,
    }
    # Admin governance
    assert has_permission(RoleCode.ORG_ADMIN, "org:members:manage")
    assert not has_permission(RoleCode.PLANT_MANAGER, "org:members:manage")
    assert not has_permission(RoleCode.MAINTENANCE_ENGINEER, "org:members:manage")
    # HITL Approval boundary: technicians MUST NOT approve AI work orders
    assert has_permission(RoleCode.ORG_ADMIN, "approvals:decide")
    assert has_permission(RoleCode.MAINTENANCE_ENGINEER, "approvals:decide")
    assert has_permission(RoleCode.PLANT_MANAGER, "approvals:decide")
    assert not has_permission(RoleCode.MAINTENANCE_TECHNICIAN, "approvals:decide")


def test_slugify_org_name_edge_cases() -> None:
    assert slugify_org_name("Apex Industrial Manufacturing!") == "apex-industrial-manufacturing"
    assert slugify_org_name("   ---   ") == "org"
    assert len(slugify_org_name("A" * 150)) <= 80


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/users/me"),
        ("GET", "/api/v1/organizations/current"),
        ("GET", "/api/v1/organizations/current/members"),
        ("GET", "/api/v1/organizations/current/audit-logs"),
    ],
)
async def test_protected_routes_reject_unauthenticated_requests(method: str, path: str) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.request(method, path)
    assert res.status_code == 401

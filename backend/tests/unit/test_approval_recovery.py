"""Approving after a restart (lost LangGraph checkpoint) must never succeed silently."""

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from app.api.v1.investigations import decide_approval
from app.schemas.investigations import ApprovalDecisionRequest


async def test_approval_without_checkpoint_is_rejected_with_409() -> None:
    approval = SimpleNamespace(
        status="pending",
        agent_execution=SimpleNamespace(thread_id="lost-after-restart"),
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = approval
    db = AsyncMock()
    db.execute.return_value = result
    ctx = SimpleNamespace(organization=SimpleNamespace(id=uuid.uuid4()))

    with pytest.raises(HTTPException) as exc:
        await decide_approval(uuid.uuid4(), ApprovalDecisionRequest(decision="approved"), ctx, db)

    assert exc.value.status_code == 409
    assert approval.status == "pending"
    db.commit.assert_not_called()

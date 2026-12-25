"""Unit tests for RAG evaluation metrics math and observability auth."""

import httpx
import pytest

from app.main import app
from app.rag.evaluation import (
    abstention_accuracy,
    citation_accuracy,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)


def test_rag_metrics_math() -> None:
    retrieved = ["d2", "d1", "d4", "d3"]
    relevant = {"d1", "d3"}

    assert recall_at_k(retrieved, relevant, k=2) == pytest.approx(0.5)
    assert recall_at_k(retrieved, relevant, k=4) == pytest.approx(1.0)
    assert precision_at_k(retrieved, relevant, k=2) == pytest.approx(0.5)
    assert reciprocal_rank(retrieved, relevant) == pytest.approx(0.5)
    assert 0.0 < ndcg_at_k(retrieved, relevant, k=4) <= 1.0
    assert citation_accuracy(["CIT-1", "CIT-99"], {"CIT-1", "CIT-2"}) == pytest.approx(0.5)
    assert abstention_accuracy([(True, True), (False, False), (True, False)]) == pytest.approx(
        2 / 3
    )


@pytest.mark.asyncio
async def test_evaluations_summary_requires_auth() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/evaluations/summary")
    assert res.status_code == 401

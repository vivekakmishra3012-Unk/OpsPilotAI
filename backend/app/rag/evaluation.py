"""Deterministic RAG and Agent evaluation metrics (zero LLM-guessed numbers)."""

import math
from dataclasses import dataclass


def recall_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float:
    if not relevant_ids:
        return 1.0
    top_k = set(retrieved_ids[:k])
    return len(top_k & relevant_ids) / len(relevant_ids)


def precision_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float:
    if k <= 0:
        return 0.0
    top_k = retrieved_ids[:k]
    if not top_k:
        return 0.0
    return sum(1 for doc_id in top_k if doc_id in relevant_ids) / len(top_k)


def reciprocal_rank(retrieved_ids: list[str], relevant_ids: set[str]) -> float:
    for rank, doc_id in enumerate(retrieved_ids, start=1):
        if doc_id in relevant_ids:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float:
    if not relevant_ids or k <= 0:
        return 0.0
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, doc_id in enumerate(retrieved_ids[:k], start=1)
        if doc_id in relevant_ids
    )
    ideal_hits = min(len(relevant_ids), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return dcg / idcg if idcg > 0 else 0.0


def citation_accuracy(cited_ids: list[str], valid_ids: set[str]) -> float:
    if not cited_ids:
        return 1.0
    return sum(1 for cid in cited_ids if cid in valid_ids) / len(cited_ids)


def abstention_accuracy(cases: list[tuple[bool, bool]]) -> float:
    """Compute accuracy over (expected_abstain, did_abstain) tuples."""
    if not cases:
        return 0.0
    correct = sum(1 for expected, actual in cases if expected == actual)
    return correct / len(cases)


@dataclass(frozen=True)
class EvalSummary:
    name: str
    queries: int
    recall_at_3: float
    precision_at_3: float
    mrr: float
    ndcg_at_3: float
    abstention_accuracy: float

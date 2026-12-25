"""Hybrid RRF fusion, reranker seam, evidence sufficiency check, and citation verifier."""

import re
from dataclasses import dataclass, field
from typing import Literal, Protocol

EvidenceSufficiency = Literal["sufficient", "partial", "insufficient"]


@dataclass(frozen=True)
class RetrievalCandidate:
    """Unified chunk representation shared across dense, lexical, and fused stages."""

    chunk_id: str
    document_id: str
    file_name: str
    page_number: int | None
    category: str
    equipment_id: str | None
    content: str
    dense_score: float | None = None
    lexical_score: float | None = None
    rrf_score: float = 0.0
    rerank_score: float | None = None
    citation_id: str = ""
    sources: list[str] = field(default_factory=list)


class Reranker(Protocol):
    def rerank(
        self, query: str, candidates: list[RetrievalCandidate], top_k: int
    ) -> list[RetrievalCandidate]: ...


class PassThroughReranker:
    """Default lightweight reranker preserving RRF order (swap with CrossEncoder anytime)."""

    def rerank(
        self, _query: str, candidates: list[RetrievalCandidate], top_k: int
    ) -> list[RetrievalCandidate]:
        return candidates[:top_k]


def reciprocal_rank_fusion(
    dense_hits: list[RetrievalCandidate],
    lexical_hits: list[RetrievalCandidate],
    *,
    k: int = 60,
    w_dense: float = 1.0,
    w_lexical: float = 1.0,
) -> list[RetrievalCandidate]:
    """Fuse dense vector and lexical BM25/FTS rankings via Reciprocal Rank Fusion."""
    merged: dict[str, RetrievalCandidate] = {}
    scores: dict[str, float] = {}
    origins: dict[str, list[str]] = {}

    for rank, item in enumerate(dense_hits, start=1):
        cid = item.chunk_id
        scores[cid] = scores.get(cid, 0.0) + w_dense / (k + rank)
        origins.setdefault(cid, []).append("dense")
        if cid not in merged:
            merged[cid] = item
        else:
            prev = merged[cid]
            merged[cid] = RetrievalCandidate(
                **{**prev.__dict__, "dense_score": item.dense_score}
            )

    for rank, item in enumerate(lexical_hits, start=1):
        cid = item.chunk_id
        scores[cid] = scores.get(cid, 0.0) + w_lexical / (k + rank)
        origins.setdefault(cid, []).append("lexical")
        if cid not in merged:
            merged[cid] = item
        else:
            prev = merged[cid]
            merged[cid] = RetrievalCandidate(
                **{**prev.__dict__, "lexical_score": item.lexical_score}
            )

    ranked = sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
    result: list[RetrievalCandidate] = []
    for idx, (cid, rrf) in enumerate(ranked, start=1):
        base = merged[cid]
        result.append(
            RetrievalCandidate(
                chunk_id=base.chunk_id,
                document_id=base.document_id,
                file_name=base.file_name,
                page_number=base.page_number,
                category=base.category,
                equipment_id=base.equipment_id,
                content=base.content,
                dense_score=base.dense_score,
                lexical_score=base.lexical_score,
                rrf_score=round(rrf, 6),
                rerank_score=base.rerank_score,
                citation_id=f"CIT-{idx}",
                sources=sorted(set(origins[cid])),
            )
        )
    return result


def assess_evidence_sufficiency(
    candidates: list[RetrievalCandidate],
    *,
    min_rrf_score: float = 0.012,
) -> EvidenceSufficiency:
    """Explicit abstention gate preventing hallucination on weak/empty retrieval."""
    if not candidates:
        return "insufficient"
    top_score = candidates[0].rrf_score
    both_agreed = "dense" in candidates[0].sources and "lexical" in candidates[0].sources
    if top_score >= min_rrf_score * 2 or (top_score >= min_rrf_score and both_agreed):
        return "sufficient"
    if top_score >= min_rrf_score:
        return "partial"
    return "insufficient"


def format_untrusted_context(candidates: list[RetrievalCandidate]) -> str:
    """Wrap retrieved chunks inside explicit untrusted-data XML delimiters."""
    blocks = []
    for c in candidates:
        page = c.page_number if c.page_number is not None else "n/a"
        safe_name = c.file_name.replace('"', "")
        blocks.append(
            f'<untrusted_source id="{c.citation_id}" document="{safe_name}" page="{page}">\n'
            f"{c.content}\n"
            f"</untrusted_source>"
        )
    return "\n\n".join(blocks)


_CIT_PATTERN = re.compile(r"\bCIT-\d+\b")


def verify_citations(
    cited_ids: list[str],
    valid_candidates: list[RetrievalCandidate],
) -> tuple[list[str], list[str]]:
    """Deterministically separate valid citation IDs from hallucinated ones."""
    valid_set = {c.citation_id for c in valid_candidates}
    verified: list[str] = []
    removed: list[str] = []
    seen: set[str] = set()
    for cid in cited_ids:
        norm = cid.strip().upper()
        if norm in seen:
            continue
        seen.add(norm)
        if norm in valid_set:
            verified.append(norm)
        else:
            removed.append(norm)
    return verified, removed


def extract_citation_ids_from_text(text: str) -> list[str]:
    """Extract all CIT-N markers referenced in generated prose."""
    return list(dict.fromkeys(_CIT_PATTERN.findall(text.upper())))

"""Run reproducible retrieval benchmark on the synthetic M-102 manual.

Compares Dense-only (LocalHashEmbeddingProvider), Lexical-only (token overlap),
and Hybrid RRF fusion on datasets/evaluation/golden_rag_qa.jsonl.
Writes real measured results to docs/evaluation/EVALUATION_REPORT.md.
"""

import asyncio
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.rag.chunker import chunk_segments  # noqa: E402
from app.rag.embeddings import LocalHashEmbeddingProvider  # noqa: E402
from app.rag.evaluation import (  # noqa: E402
    abstention_accuracy,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.rag.parser import parse_document  # noqa: E402
from app.rag.retrieval import (  # noqa: E402
    RetrievalCandidate,
    reciprocal_rank_fusion,
)

_WORD_RE = re.compile(r"[a-z0-9_.-]+")


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na > 0 and nb > 0 else 0.0


def _lex_score(query: str, text: str) -> float:
    q_toks = set(_WORD_RE.findall(query.lower()))
    d_toks = set(_WORD_RE.findall(text.lower()))
    if not q_toks:
        return 0.0
    return len(q_toks & d_toks) / len(q_toks)


async def run() -> None:
    manual_path = ROOT / "datasets" / "synthetic" / "M-102_Induction_Motor_Manual.txt"
    golden_path = ROOT / "datasets" / "evaluation" / "golden_rag_qa.jsonl"

    segments = parse_document("txt", manual_path.read_bytes())
    chunks = chunk_segments(
        segments,
        document_title="M-102 Induction Motor Manual",
        chunk_size_chars=380,
        chunk_overlap_chars=60,
        contextual_prefix=False,
    )

    embedder = LocalHashEmbeddingProvider(dimension=768)
    chunk_vecs = await embedder.embed_documents([c.content for c in chunks])
    questions = [json.loads(line) for line in golden_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    modes = ("dense", "lexical", "hybrid")
    report_rows: list[dict[str, float | str | int]] = []

    for mode in modes:
        recalls, precisions, mrrs, ndcgs = [], [], [], []
        abst_cases: list[tuple[bool, bool]] = []

        for q in questions:
            query = q["query"]
            term = q["must_contain_term"].lower()
            expected_abstain = bool(q["expected_unanswerable"])

            relevant_ids = (
                {f"c{c.chunk_index}" for c in chunks if term in c.content.lower()}
                if term
                else set()
            )

            q_vec = await embedder.embed_query(query)
            dense_scored = sorted(
                [
                    (f"c{c.chunk_index}", _cosine(q_vec, vec), c)
                    for c, vec in zip(chunks, chunk_vecs, strict=True)
                ],
                key=lambda x: x[1],
                reverse=True,
            )
            lex_scored = sorted(
                [(f"c{c.chunk_index}", _lex_score(query, c.content), c) for c in chunks],
                key=lambda x: x[1],
                reverse=True,
            )

            dense_cands = [
                RetrievalCandidate(
                    chunk_id=cid,
                    document_id="m102",
                    file_name=manual_path.name,
                    page_number=c.page_number,
                    category="manual",
                    equipment_id="M-102",
                    content=c.content,
                    dense_score=sc,
                )
                for cid, sc, c in dense_scored
                if sc > 0
            ]
            lex_cands = [
                RetrievalCandidate(
                    chunk_id=cid,
                    document_id="m102",
                    file_name=manual_path.name,
                    page_number=c.page_number,
                    category="manual",
                    equipment_id="M-102",
                    content=c.content,
                    lexical_score=sc,
                )
                for cid, sc, c in lex_scored
                if sc > 0
            ]

            if mode == "dense":
                ranked_ids = [c.chunk_id for c in dense_cands]
                top_score = dense_cands[0].dense_score or 0.0 if dense_cands else 0.0
                did_abstain = top_score < 0.22
            elif mode == "lexical":
                ranked_ids = [c.chunk_id for c in lex_cands]
                top_score = lex_cands[0].lexical_score or 0.0 if lex_cands else 0.0
                did_abstain = top_score < 0.25
            else:
                fused = reciprocal_rank_fusion(dense_cands, lex_cands, k=60)
                ranked_ids = [c.chunk_id for c in fused]
                top_dense = dense_cands[0].dense_score or 0.0 if dense_cands else 0.0
                top_lex = lex_cands[0].lexical_score or 0.0 if lex_cands else 0.0
                did_abstain = top_dense < 0.22 and top_lex < 0.25

            abst_cases.append((expected_abstain, did_abstain))
            if not expected_abstain:
                recalls.append(recall_at_k(ranked_ids, relevant_ids, k=3))
                precisions.append(precision_at_k(ranked_ids, relevant_ids, k=3))
                mrrs.append(reciprocal_rank(ranked_ids, relevant_ids))
                ndcgs.append(ndcg_at_k(ranked_ids, relevant_ids, k=3))

        n = max(1, len(recalls))
        report_rows.append(
            {
                "mode": mode,
                "answerable_q": len(recalls),
                "recall_3": round(sum(recalls) / n, 3),
                "precision_3": round(sum(precisions) / n, 3),
                "mrr": round(sum(mrrs) / n, 3),
                "ndcg_3": round(sum(ndcgs) / n, 3),
                "abstention_acc": round(abstention_accuracy(abst_cases), 3),
            }
        )

    out_dir = ROOT / "docs" / "evaluation"
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# OpsPilot AI — Measured RAG Baseline Evaluation Report",
        "",
        "> **Honesty Note:** These metrics are actually measured by `scripts/run_eval.py`",
        "> on the small synthetic fixture (`datasets/synthetic/M-102_Induction_Motor_Manual.txt`",
        "> + 7 golden questions in `datasets/evaluation/golden_rag_qa.jsonl`) using",
        "> `LocalHashEmbeddingProvider` (offline baseline, not Gemini neural embeddings).",
        "> Re-run with `EMBEDDING_PROVIDER=gemini` and a larger corpus for production benchmarks.",
        "",
        f"- **Chunks indexed:** {len(chunks)}",
        f"- **Golden questions:** {len(questions)} (5 answerable, 2 unanswerable)",
        "",
        "| Retrieval Mode | Answerable Qs | Recall@3 | Precision@3 | MRR | NDCG@3 | Abstention Acc |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in report_rows:
        lines.append(
            f"| `{r['mode']}` | {r['answerable_q']} | {r['recall_3']:.3f} | "
            f"{r['precision_3']:.3f} | {r['mrr']:.3f} | {r['ndcg_3']:.3f} | {r['abstention_acc']:.3f} |"
        )
    report_path = out_dir / "EVALUATION_REPORT.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    asyncio.run(run())

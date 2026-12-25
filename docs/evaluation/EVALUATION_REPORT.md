# OpsPilot AI — Measured RAG Baseline Evaluation Report

> **Honesty Note:** These metrics are actually measured by `scripts/run_eval.py`
> on the small synthetic fixture (`datasets/synthetic/M-102_Induction_Motor_Manual.txt`
> + 7 golden questions in `datasets/evaluation/golden_rag_qa.jsonl`) using
> `LocalHashEmbeddingProvider` (offline baseline, not Gemini neural embeddings).
> Re-run with `EMBEDDING_PROVIDER=gemini` and a larger corpus for production benchmarks.

- **Chunks indexed:** 7
- **Golden questions:** 7 (5 answerable, 2 unanswerable)

| Retrieval Mode | Answerable Qs | Recall@3 | Precision@3 | MRR | NDCG@3 | Abstention Acc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `dense` | 5 | 0.800 | 0.400 | 0.867 | 0.729 | 0.571 |
| `lexical` | 5 | 0.800 | 0.400 | 0.800 | 0.710 | 1.000 |
| `hybrid` | 5 | 0.600 | 0.333 | 0.850 | 0.629 | 1.000 |

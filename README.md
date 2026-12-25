<div align="center">

# ⚙️ OpsPilot AI

**Industrial maintenance intelligence: search the manuals, detect sensor anomalies, investigate faults, and approve every action.**

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs)
![TypeScript](https://img.shields.io/badge/TypeScript-strict-3178C6?logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-9_nodes-1C3C3C)
![Qdrant](https://img.shields.io/badge/Qdrant-vector_search-DC244C)
![Tests](https://img.shields.io/badge/tests-73_passing-brightgreen)

![Dashboard](docs/screenshots/dashboard.png)

</div>

## Why

When a machine misbehaves, the answer is scattered across PDF manuals, sensor logs and old work orders. OpsPilot AI brings them into one multi-tenant workspace. It is **advisory only**: it has no machine-control commands, and AI-proposed work orders need human approval.

## Features

| | |
| :-- | :-- |
| 🔎 **Hybrid RAG** | Qdrant vector search + PostgreSQL full-text search, merged with Reciprocal Rank Fusion, with citations |
| 📈 **Sensor analytics** | Z-score, IQR and Isolation Forest anomaly detection on CSV logs, computed in Python, never by an LLM |
| 🧠 **Fault classifier** | Random Forest over vibration, bearing temperature and current (5 conditions) |
| 🔀 **Investigations** | 9-node LangGraph workflow with evidence verification and a human approval pause |
| 💬 **Copilot** | Streaming (SSE) chat over your manuals, using Ollama, Gemini, OpenAI or Anthropic |
| 🛠️ **Operations** | Equipment registry, incidents, work orders, dashboard and audit trail |
| 🔐 **Security** | JWT with refresh tokens, Argon2id hashing, 4 roles, organization-level data isolation |

## Screenshots

| Sensor anomaly detection | Investigation trace |
| :--: | :--: |
| ![Sensors](docs/screenshots/sensors.png) | ![Investigations](docs/screenshots/investigations.png) |

![Landing page](docs/screenshots/landing.png)

## Architecture

```mermaid
flowchart LR
    UI[Next.js 15 UI] -->|REST + SSE| API[FastAPI]
    API --> PG[(PostgreSQL<br/>data + full-text)]
    API --> QD[(Qdrant<br/>vectors)]
    API --> RD[(Redis)]
    API --> LG[LangGraph workflow]
    API --> ML[Pandas / scikit-learn]
    API --> LLM[LLM provider]
```

### Investigation workflow

```mermaid
flowchart LR
    S[Supervisor] --> R[Retrieval] --> SA[Sensor analysis] --> D[Diagnostic] --> V[Evidence verifier]
    V -->|retry| D
    V --> REC[Recommendation] --> H{Human approval}
    H -->|approved| A[Create work order] --> P[Persist]
    H -->|rejected| P
    S -->|unclear request| P
    REC -->|no action| P
```

## Quick start

**You need:** Python 3.11+, Node.js 22, Docker. Optional: [Ollama](https://ollama.com) for Copilot answers (`ollama pull qwen2.5:3b`).

```bash
# 1. Configure and start PostgreSQL, Qdrant and Redis
cp .env.example .env          # then set JWT_SECRET_KEY to a long random string
docker compose up -d

# 2. Backend
cd backend
python -m venv .venv
source .venv/bin/activate     # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
alembic upgrade head
python ../scripts/train_fault_model.py
python ../scripts/seed_demo.py
uvicorn app.main:app --reload --port 8000

# 3. Frontend (second terminal)
cd frontend
npm ci
npm run dev
```

Open <http://localhost:3000> (API docs at <http://localhost:8000/docs>).

**Demo login** (local synthetic data only): `demo.admin@opspilot-demo.com` / `DemoOpsPilot!2026`

## Testing

```bash
cd backend
pytest -v                               # 73 unit and security tests
ruff check app tests migrations
python ../scripts/verify_live_stack.py  # 18 end-to-end checks, API must be running

cd ../frontend
npm run typecheck && npm run build
```

GitHub Actions runs lint, tests, migration validation, type checking and the production build.

## Measured results

All data is **synthetic**, so these numbers show the pipeline works, not real-plant accuracy.

**Fault classifier** (2,000 samples, 400 held out): 94.25% accuracy, 0.942 macro F1, 0.934 ± 0.010 5-fold CV F1.

**Retrieval** (7 chunks, 7 questions, offline hash embeddings):

| Mode | Recall@3 | MRR | Abstention accuracy |
| :-- | :--: | :--: | :--: |
| Dense | 0.80 | 0.87 | 0.57 |
| Lexical | 0.80 | 0.80 | 1.00 |
| Hybrid | 0.60 | 0.85 | 1.00 |

Hybrid currently trails on recall in this small baseline. A larger corpus and neural embeddings are the next experiment.

## Current limitations

- Investigation diagnosis and recommendations are rule-based. The LLM is used in the Copilot.
- Paused approvals are held in memory, so a server restart means re-running the investigation.
- Default embeddings are an offline hashing baseline. Set `EMBEDDING_PROVIDER=gemini` for semantic search.
- Redis is provisioned and health-checked but not yet used for caching or queues.
- Not deployed yet. The files in `docs/` are design documents and include planned features.

## Project layout

```
backend/    FastAPI app, migrations, tests
frontend/   Next.js app
scripts/    seed, training, evaluation and verification
datasets/   synthetic manual, sensor logs and golden questions
docs/       design documents
```

[Architecture](docs/architecture/SYSTEM_ARCHITECTURE.md) · [API](docs/api/API_DOCUMENTATION.md) · [Security](docs/SECURITY.md) · [Deployment](docs/DEPLOYMENT.md) · [Contributing](CONTRIBUTING.md)

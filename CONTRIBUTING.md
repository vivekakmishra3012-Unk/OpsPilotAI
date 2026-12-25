# Contributing to OpsPilot AI

Thank you for contributing to OpsPilot AI. This repository follows strict engineering, security, and AI reliability standards.

## Local Setup

1. Copy `.env.example` to `.env` and set a strong `JWT_SECRET_KEY`.
2. Start infrastructure (`docker compose up -d` or configure cloud URLs in `.env`).
3. Backend setup:
   ```powershell
   cd backend
   uv venv .venv
   uv pip install -e ".[dev]" --python .venv\Scripts\python.exe
   .venv\Scripts\alembic.exe upgrade head
   ```
4. Seed demo organization (**Apex Industrial Manufacturing — Demo Org**):
   ```powershell
   backend\.venv\Scripts\python.exe scripts\seed_demo.py
   ```
5. Frontend setup:
   ```powershell
   cd frontend
   npm ci
   npm run dev
   ```

## Engineering Rules

- **No fake data or dead buttons:** Never hardcode KPI metrics or leave placeholder controls in the UI.
- **Tenant isolation everywhere:** Every SQL query, Qdrant search/delete, Redis key, and storage path must be scoped by `organization_id` from verified membership.
- **AI safety:** Wrap all retrieved documents in `<untrusted_source>` delimiters. Never add autonomous PLC/SCADA control tools. Keep human approval mandatory before write actions.
- **Deterministic math:** Sensor statistics and anomaly detection belong strictly in Python (`Pandas`/`NumPy`/`Scikit-learn`), never in an LLM prompt.
- **Measure before claiming:** Run `scripts/run_eval.py` before changing chunking, retrieval, prompts, or models, and record results in `docs/evaluation/EVALUATION_REPORT.md`.

## Required Pre-PR Checks

```powershell
# Backend
cd backend
.venv\Scripts\ruff.exe check app tests migrations
.venv\Scripts\pytest.exe -v
.venv\Scripts\alembic.exe upgrade head --sql

# Frontend
cd frontend
npm run typecheck
npm run build
```

## Updating Documentation

Document any schema or API contract changes in `docs/architecture/DATABASE_SCHEMA.md` and `docs/api/API_DOCUMENTATION.md`.

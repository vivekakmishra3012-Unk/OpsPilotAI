# OpsPilot AI — System Architecture

**Document Version:** 1.0 (Phase 0)  
**Status:** Draft for Review  
**Last Updated:** 2026-12-20

---

## 1. Architectural Style: Modular Monolith

OpsPilot AI is architected as a **modular monolith** with cleanly separated internal boundaries and asynchronous background workers—avoiding premature microservices while preserving clear extraction seams for future growth.

### Major Architecture Decisions (ADRs)

| ID | Decision | Why Selected | Alternatives Considered | Key Trade-offs |
| :--- | :--- | :--- | :--- | :--- |
| ADR-01 | **Modular Monolith** (FastAPI + domain packages) | Fastest iteration, single deployment unit, ACID transactions across incidents/WOs/approvals, easy local debugging | Microservices per module | Shared runtime blast radius (mitigated via background workers + strict module boundaries + timeouts) |
| ADR-02 | **Next.js (App Router) + TypeScript + Shadcn UI + TanStack Query** | Mature enterprise SaaS ergonomics, strong typing, accessible Radix-based primitives, clean server/client caching | Vite SPA, Streamlit/Gradio | Slightly steeper SSR/client-boundary discipline; non-commercial Vercel Hobby restriction requires alternative/paid plan for commercial launch |
| ADR-03 | **PostgreSQL as single source of truth** | Relational integrity, ACID transactions, JSONB flexibility where needed, native full-text search (`tsvector` / BM25-style ranking), LangGraph Postgres checkpointer | MongoDB, SQLite | Schema migrations require Alembic discipline; large binary files must live outside Postgres |
| ADR-04 | **Qdrant for vector search + Postgres FTS/BM25 hybrid** | Purpose-built payload filtering (`organization_id`, `equipment_id`), snapshots, local Docker + Cloud parity, strong recall/latency | `pgvector` only, Pinecone, Chroma | Extra infrastructure component to operate; requires keeping Postgres doc lifecycle synced with Qdrant deletes (solved via deletion ledger + reconciliation job) |
| ADR-05 | **Gemini primary LLM + Provider Abstraction** | Fast/low-cost Flash tier for routing/extraction/chat, strong structured outputs, optional OpenAI & Anthropic adapters without refactoring business logic | Hardcoding OpenAI or Gemini SDK directly | Minor abstraction layer overhead; free Gemini AI Studio tier trains on prompts (must switch to paid tier before real customer data) |
| ADR-06 | **LangGraph with `AsyncPostgresSaver`** | Explicit state machine, conditional edges, native `interrupt()` HITL pause/resume, persistent checkpoints surviving restarts | Custom while-loop agent, CrewAI, AutoGen | Requires careful state schema evolution and idempotency keys on side-effecting nodes |
| ADR-07 | **Redis + Celery (with broker abstraction caveat)** | Battle-tested background jobs for PDF parsing, embeddings, large CSV analytics, report generation, batch evals | FastAPI `BackgroundTasks` (lost on crash), Temporal (heavy) | **Upstash caveat:** Celery continuously polls Redis and can exhaust Upstash's 500k commands/mo free limit; configure tuned polling or use local/managed non-metered Redis in production (e.g., Render Key Value / Railway / self-hosted) |
| ADR-08 | **Deterministic Python Analytics (Pandas/NumPy/Scikit-learn)** | Reproducible math, zero token cost, verifiable outlier scores, handles 100k+ rows | Asking LLM to inspect raw CSV text | Requires schema mapping/validation UI for messy customer CSVs |
| ADR-09 | **Object Storage Abstraction (`local` / S3-R2)** | Decouples file storage from stateless API containers; Cloudflare R2 offers 10 GB free + $0 egress | Storing blobs in Postgres or container disk | Container disk on Render free tier is ephemeral; R2 or S3 must be used in deployed envs |

---

## 2. System Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Frontend Layer (Next.js / TypeScript)"]
        UI["Industrial SaaS UI (Dashboard, Equipment, KB, Incidents, WOs, Copilot)"]
        RQ["TanStack Query + SSE Stream Client"]
        UI --> RQ
    end

    subgraph Edge["API & Gateway Layer"]
        API["FastAPI Modular Monolith (REST + SSE)"]
        MW["Auth / RBAC / Tenant Guard / Rate Limiter / Request ID"]
        API --- MW
    end

    subgraph Domain["Backend Domain Modules"]
        AUTH["Auth & Organizations"]
        EQP["Equipment & Sensors"]
        DOC["Document Management"]
        INC["Incidents & Work Orders"]
        ANL["BI Analytics & Reporting"]
        RAG["Hybrid RAG Engine"]
        LG["LangGraph Investigation Engine"]
        DATA["Python Sensor Analytics Engine"]
        LLM["LLM Provider Abstraction (Gemini / OpenAI / Anthropic)"]
        TOOL["Controlled Tool Registry"]
    end

    subgraph Async["Background Processing"]
        CEL["Celery Workers (Ingestion, Embeddings, CSV, Reports, Evals)"]
    end

    subgraph Stores["Data & Storage Layer"]
        PG["PostgreSQL (Source of Truth + FTS + LangGraph Checkpoints)"]
        QD["Qdrant (Dense Vectors + Tenant Payload Metadata)"]
        RD["Redis (Job Broker + Tenant-Scoped Cache + Rate Limits)"]
        OBJ["Object Storage (Local Dev / Cloudflare R2 / S3)"]
    end

    subgraph Obs["Observability & Evaluation"]
        LS["LangSmith (Optional LLM/Graph Tracing)"]
        OT["OpenTelemetry + Structured JSON Logs"]
        EV["Eval Harness (RAG + Agent Metrics)"]
    end

    RQ -->|"HTTPS / JSON / SSE"| API
    API --> AUTH & EQP & DOC & INC & ANL & RAG & LG & DATA
    LG --> TOOL
    TOOL --> RAG & DATA & INC & EQP
    RAG --> LLM & QD & PG
    LG --> LLM & PG
    DOC -->|"Enqueue job"| RD
    ANL -->|"Large CSV / PDF export"| RD
    RD --> CEL
    CEL --> DOC & RAG & DATA & ANL & EV
    CEL --> PG & QD & OBJ
    AUTH & EQP & DOC & INC & ANL --> PG
    DOC --> OBJ
    API --> RD
    LLM -.->|"Redacted traces"| LS
    API -.-> OT
    CEL -.-> OT
```

---

## 3. Component Interaction Diagram (Investigation + HITL Flow)

```mermaid
sequenceDiagram
    actor Eng as Maintenance Engineer
    participant FE as Next.js Frontend
    participant API as FastAPI Backend
    participant LG as LangGraph Engine
    participant RAG as Hybrid RAG (Qdrant+PG)
    participant PY as Sensor Analytics (Pandas/SKLearn)
    participant DB as PostgreSQL
    participant Tech as Technician UI

    Eng->>FE: Click "Run Investigation" on M-102 + CSV dataset
    FE->>API: POST /api/v1/investigations (org JWT)
    API->>API: Verify RBAC & org membership
    API->>LG: Start graph thread_id (org-scoped)
    LG->>DB: Persist checkpoint (supervisor -> router)
    par Parallel Evidence Gathering
        LG->>RAG: Retrieve manuals & historical incidents (filter org_id, eq_id)
        RAG-->>LG: Top-K cited chunks + scores
    and
        LG->>PY: Analyze dataset_id deterministically
        PY-->>LG: Stats, anomalies, data quality warnings
    end
    LG->>LG: Diagnostic -> Evidence Verifier -> Recommendation
    LG->>DB: Save pending Approval + checkpoint at interrupt()
    LG-->>FE: SSE status "awaiting_approval" + structured recommendation

    Eng->>FE: Review evidence, edit notes, click "Approve Work Order"
    FE->>API: POST /api/v1/approvals/{id}/decision (Idempotency-Key)
    API->>API: Verify role >= maintenance_engineer & org match
    API->>DB: Record approval decision (atomic)
    API->>LG: Resume thread_id with approval payload
    LG->>DB: Idempotently create Incident + Work Order + Audit Log
    LG->>DB: Persist final checkpoint (completed)
    LG-->>FE: Return created work_order_id & incident_id
    Tech->>FE: View assigned Work Order, execute repair, record root cause
```

---

## 4. Monorepo Structure

```text
opspilot-ai/
├── frontend/
│   ├── src/
│   │   ├── app/                  # Next.js App Router pages ((auth), (dashboard), landing)
│   │   ├── components/
│   │   │   ├── ui/               # Shadcn UI primitives
│   │   │   ├── layout/           # Sidebar, header, org switcher, theme toggle
│   │   │   ├── charts/           # Recharts wrappers (health, downtime, sensor anomaly)
│   │   │   └── domain/           # Equipment, KB, Copilot, Investigation, WO components
│   │   ├── hooks/                # TanStack Query hooks & SSE stream hook
│   │   ├── lib/                  # API client, Zod schemas, formatters, constants
│   │   ├── types/                # Generated/shared TS API types
│   │   └── tests/                # Vitest component tests + Playwright E2E
│   ├── Dockerfile
│   ├── package.json
│   └── tsconfig.json
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py           # Auth, DB session, org context, RBAC guards
│   │   │   └── v1/               # Versioned REST routers (auth, orgs, equipment, docs, rag, chat, investigations, sensors, incidents, work_orders, analytics, approvals, evals)
│   │   ├── core/                 # Config (pydantic-settings), security, logging, exceptions, telemetry, rate_limit
│   │   ├── db/                   # SQLAlchemy async engine, base model, session management
│   │   ├── models/               # SQLAlchemy ORM models (tenant-scoped)
│   │   ├── schemas/              # Pydantic v2 request/response & AI structured output schemas
│   │   ├── repositories/         # Data access layer enforcing organization_id scoping
│   │   ├── services/             # Business logic orchestration (auth, eqp, docs, incidents, wos, approvals, reporting)
│   │   ├── integrations/
│   │   │   ├── llm/              # Provider abstraction (base, gemini, openai, anthropic, fallback)
│   │   │   ├── storage/          # Object storage (local, s3_r2)
│   │   │   ├── vector/           # Qdrant client & tenant filter helpers
│   │   │   └── notifications/    # Email/console/webhook adapters
│   │   ├── rag/                  # Parser, chunker, embedder, bm25, hybrid fusion, reranker, citations, prompts
│   │   ├── workflows/
│   │   │   └── langgraph/        # Typed state, nodes, routing, checkpointer, graph factory
│   │   ├── analytics/            # Sensor validator, feature extractor, anomaly detectors, fault classifier, RUL (exp)
│   │   ├── tools/                # Controlled tool registry (read vs write, schemas, permission checks)
│   │   ├── tasks/                # Celery app & tasks (ingestion, sensor_jobs, reports, evals)
│   │   └── main.py               # FastAPI factory, lifespan, middleware, health checks
│   ├── migrations/               # Alembic migrations
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   ├── e2e/
│   │   └── negative/
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── alembic.ini
│
├── datasets/
│   ├── synthetic/                # Seed manuals, sensor CSVs, incident logs
│   ├── public/                   # README + download scripts for NASA IMS / C-MAPSS (not committed raw if large)
│   └── evaluation/               # Golden RAG & agent evaluation JSONL sets
│
├── scripts/                      # seed_demo.py, run_eval.py, init_qdrant.py
├── docs/
│   ├── PRODUCT_REQUIREMENTS.md
│   ├── SECURITY.md
│   ├── TESTING.md
│   ├── DEPLOYMENT.md
│   ├── architecture/
│   │   ├── SYSTEM_ARCHITECTURE.md
│   │   ├── RAG_ARCHITECTURE.md
│   │   ├── LANGGRAPH_WORKFLOW.md
│   │   └── DATABASE_SCHEMA.md
│   ├── api/
│   │   └── API_DOCUMENTATION.md
│   └── evaluation/               # Recorded baseline & experiment reports
│
├── infrastructure/
│   └── docker/                   # Compose overrides, init scripts
├── .github/workflows/            # CI (lint, typecheck, unit/integration tests, build)
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

---

## 5. First Implementation Task (Upon Phase 0 Approval)

**Task 1.1 — Foundation & Local Infrastructure Bootstrap:**
1. Initialize `docker-compose.yml` (PostgreSQL 16, Qdrant, Redis 7) + `.env.example` + `.gitignore`.
2. Initialize `backend/` (`pyproject.toml`, `app/core/config.py`, structured logging, SQLAlchemy async setup, Alembic baseline, `/api/v1/health` checking Postgres, Qdrant, Redis).
3. Initialize `frontend/` (Next.js App Router, TypeScript strict, Tailwind, Shadcn UI base theme, API client, health check page verifying end-to-end FE ↔ BE connectivity).
4. Run smoke checks and verify `pytest` passes + health endpoint returns live dependency statuses before writing Auth models (Task 1.2).

**Why start here?** Establishing the runnable skeleton, environment configuration, and real dependency health checks first prevents building features on top of misconfigured services, Docker networking issues, or hidden import errors.

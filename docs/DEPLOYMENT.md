# OpsPilot AI — Deployment Architecture, Cost Estimates & Roadmap

**Document Version:** 1.0 (Phase 0)  
**Verified Pricing Snapshot:** December 2026  
**Status:** Draft for Review

---

## 1. Deployment Architecture

### 1.1 Environment Strategy
| Environment | Purpose | Services | Data Allowed |
| :--- | :--- | :--- | :--- |
| **Local Development** | Feature building, unit/integration tests | `docker compose up` (Postgres 16, Qdrant, Redis 7, Backend, Celery Worker, Frontend, local disk object storage) | Synthetic demo & public benchmark datasets |
| **Staging / Public Demo** | Portfolio showcase & early pilot demos | Low-cost managed tiers (see Section 2) | Synthetic demo data (Paid LLM tier **required** before real customer data) |
| **Production (Growth / AWS)** | Paying manufacturing customers | ECS Fargate / EKS or managed PaaS paid tiers, RDS PostgreSQL Multi-AZ, Qdrant Cloud Standard, ElastiCache Redis, S3, CloudFront, Secrets Manager, CloudWatch | Real customer data (strictly zero-training LLM API / Vertex AI) |

### 1.2 Initial Public Deployment Diagram

```mermaid
flowchart LR
    U["Browser / Pilot Users"] --> FE["Frontend Host (Next.js — Vercel* / Render / Cloudflare Pages)"]
    FE -->|"HTTPS REST + SSE"| BE["Backend API (FastAPI — Render Web Service)"]
    BE --> PG["PostgreSQL (Neon Serverless Free/Launch)"]
    BE --> QD["Qdrant Cloud (Free 1GB Cluster)"]
    BE --> RD["Redis (Render Key Value / Upstash*)"]
    BE --> OBJ["Object Storage (Cloudflare R2 — 10GB Free, $0 Egress)"]
    BE --> LLM["LLM API (Gemini Flash Paid Tier / AI Studio Dev)"]
    BE -.-> LS["LangSmith (Free 5k traces/mo Dev)"]
    RD --> WK["Celery Worker (Render Background Worker / Local)"]
    WK --> PG & QD & OBJ & LLM
```

> **\*Critical Free-Tier Hosting Caveats (Verified Dec 2026):**
> 1. **Vercel Hobby** is strictly **non-commercial**. For a public portfolio/demo it fits; for *any* commercial SaaS/paying pilot you must upgrade to **Vercel Pro ($20/mo)** or host Next.js on a commercially permitted host (e.g., Render / Fly.io / AWS).
> 2. **Render Free PostgreSQL** **expires permanently after 30 days** (+14-day grace period). Use **Neon Free** instead (persistent, 1 GB/project, scale-to-zero, no 30-day wipe) or upgrade to paid Postgres ($6+/mo).
> 3. **Render Free Web Service** spins down after **15 minutes of inactivity** (cold start delay) and has **no persistent disk** — which is why all uploaded documents *must* go to **Cloudflare R2**.
> 4. **Qdrant Cloud Free** (1 GB RAM, 0.5 vCPU, 4 GB disk) **suspends after 1 week of inactivity** and **deletes after 4 weeks**. Run a light keepalive ping for demos or upgrade before customer pilots.
> 5. **Upstash Redis Free** caps at **500,000 commands/month** (250 MB). Standard **Celery** workers poll Redis frequently and can exhaust 500k commands/month rapidly. Mitigation: use Upstash mainly for cache/rate-limits OR configure tuned Celery polling/broker alternatives OR use a non-command-metered Redis instance (e.g., Render Key Value / self-hosted VPS) when running 24/7 workers.
> 6. **Gemini AI Studio Free Tier** allows Google to use inputs/outputs to improve products. **Never upload confidential manufacturing customer data on the free tier.** Switch to the Paid API tier (zero-training guarantee) for real pilots.

---

## 2. Estimated Infrastructure & LLM Costs (Dec 2026)

### 2.1 Monthly Infrastructure Comparison

| Component | Dev (Local Docker) | Public Demo (Low-Cost Tier) | Small Paid Pilot (1–5 Plants) |
| :--- | :--- | :--- | :--- |
| Frontend (`Next.js`) | $0 | $0 (Vercel Hobby non-commercial) | $20 (Vercel Pro) |
| Backend API (`FastAPI`) | $0 | $0 (Render Free, sleeps 15m) or $7 (Starter always-on) | $25 (Render Standard / Railway) |
| Worker (`Celery`) | $0 | Run inline/async fallback on demo or $7 Starter | $7–$25 (always-on worker) |
| Database (`PostgreSQL`) | $0 | $0 (Neon Free, 1 GB/proj, persistent) | $19 (Neon Launch) or $15 (RDS/Render) |
| Vector DB (`Qdrant`) | $0 | $0 (Qdrant Cloud Free, 1 GB RAM / 4 GB disk) | $25–$50 (Qdrant Standard / VPS) |
| Cache/Broker (`Redis`) | $0 | $0 (Upstash Free w/ tuned polling) | $10 (Render Key Value / Managed Redis) |
| Object Storage (`Files`) | $0 | $0 (Cloudflare R2, 10 GB free, $0 egress) | $0–$2 (R2 overage minimal) |
| Observability (`LangSmith`) | $0 | $0 (Developer plan: 5,000 base traces/mo, 14d retention) | $0–$39 (Plus / usage overage) |
| **Infra Subtotal** | **$0 / mo** | **$0 – $14 / mo** | **~$106 – $176 / mo** |

### 2.2 Estimated LLM API Costs (Gemini Paid Tier Snapshot)
Based on verified Dec 2026 pricing (per 1M tokens):
- **Flash-Lite** (classification, title gen, simple routing): ~$0.25–$0.30 input / $1.50–$2.50 output.
- **Flash** (RAG synthesis, diagnostic, verifier, chat): ~$0.75 input / $3.75 output (intro/standard; baseline up to $1.50 / $7.50).
- **Pro** (optional high-complexity fallback): ~$2.00 input / $12.00 output (<200k context).

**Illustrative Investigation Cost Calculation (Paid Flash Tier at $0.75 / $3.75 per 1M):**
- 1 full LangGraph investigation (~5 LLM calls: supervisor + optional rewrite + diagnostic + verifier + recommendation):
  - ~12,000 input tokens = `0.012 × $0.75` ≈ `$0.009`
  - ~3,000 output tokens (incl. structured JSON/reasoning) = `0.003 × $3.75` ≈ `$0.011`
  - **Estimated cost per full investigation:** **~$0.02** (range **$0.01–$0.05** depending on reasoning tokens & baseline rate).
- **500 investigations / month:** **~$5 – $25 / month**.
- **Cost controls:** Use Flash-Lite for routing/titles, cap `MAX_STEPS` & `MAX_VERIFY_RETRIES`, cache repeated RAG queries per org, track per-org `estimated_cost_usd` in `agent_executions`.

*(Note: Actual billed costs depend on selected model iteration, thinking tokens, and prompt size—Phase 7 measures exact observed tokens from LangSmith + `agent_executions`.)*

---

## 3. Development Roadmap & Milestones (Phases 0–9)

| Phase | Name | Core Deliverables | Exit Criteria / Milestone |
| :---: | :--- | :--- | :--- |
| **0** | **Product Discovery & Architecture** | PRD, FR/NFR, ADRs, System/RAG/LangGraph diagrams, DB Schema, API Spec, Security Threat Model, Test/Deploy Plan, Cost Estimates | **Architecture reviewed & approved by you** |
| **1** | **SaaS Foundation** | Docker Compose, FastAPI skeleton, Alembic migrations, Auth (JWT + refresh rotation), Orgs + 4-role RBAC, Audit logs, Equipment CRUD + 360° page, Live Dashboard, Next.js layout | Tests pass; user can register, create org, add machine, see live DB dashboard |
| **2** | **Knowledge Base & Hybrid RAG** | Multi-format upload (PDF/TXT/CSV/XLSX/DOCX), object storage abstraction, Celery ingestion worker, Qdrant + Postgres FTS hybrid RRF, reranker interface, citations, golden eval baseline | Upload → `indexed` → cited hybrid search; Recall@K baseline recorded; cross-tenant test passes |
| **3** | **AI Copilot** | Model abstraction (Gemini + OpenAI/Anthropic), prompt registry, persistent conversations, SSE streaming, epistemic response rendering (Facts/Observations/Hypotheses/Steps), file attach | Multi-turn grounded chat works with clickable citations & explicit insufficient-evidence handling |
| **4** | **LangGraph Investigation Engine** | 9-node stateful graph, `AsyncPostgresSaver` checkpointer, conditional routing, verification loop, `interrupt()` HITL approval/resume, idempotency keys, trace logging | Investigation survives restart, pauses for approval, creates 1 WO on double-approve |
| **5** | **Industrial Data Analytics** | Deterministic Pandas/NumPy/Scikit-learn pipeline, validation/quality report, Z-score/IQR/IsolationForest, rolling trends, Recharts overlays, fault classifier (labeled), experimental NASA C-MAPSS RUL | Real anomaly math on synthetic + NASA IMS bearing data; malformed CSV tests pass |
| **6** | **Business Workflow Automation** | Full Incident lifecycle, Work Orders, technician assignment & repair report upload, BI Analytics, CSV/PDF exports, in-app notifications, full `seed_demo.py` | Complete 14-step E2E Playwright journey passes |
| **7** | **Evaluation, Observability & Hardening** | LangSmith + OpenTelemetry integration, RAG/Agent evaluation dashboard, cost tracking, negative security/injection test sweep, rate limiting | Measured evaluation report in `docs/evaluation/`; zero critical security test failures |
| **8** | **Deployment & CI/CD** | GitHub Actions CI, Docker prod builds, public deployment (Render + Neon + Qdrant Cloud + R2), migrations, backup/recovery runbook | Public URL live, reproducible setup verified |
| **9** | **Real-World Validation** | Pilot onboarding, user feedback sessions, measured workflow improvements, case study | At least 1 external pilot user completes full workflow with documented feedback |

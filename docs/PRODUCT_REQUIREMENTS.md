# OpsPilot AI — Product Requirements Document (PRD)

**Document Version:** 1.0 (Phase 0 — Architecture & Discovery)  
**Status:** Draft for Review  
**Last Updated:** 2026-12-20

---

## 1. Product Vision & Business Problem

### 1.1 Vision
OpsPilot AI is a multi-tenant, agentic industrial operations and predictive maintenance intelligence SaaS platform. It unifies fragmented operational knowledge—equipment manuals, historical maintenance logs, sensor time-series data, inspection reports, and work orders—into one evidence-backed investigation and workflow coordination workspace.

> **Safety & Positioning Boundary:** OpsPilot AI is an **advisory and workflow coordination platform**, not a real-time PLC/SCADA controller. It never issues autonomous machine-control commands, changes setpoints, or bypasses human authorization for physical maintenance actions.

### 1.2 The Real-World Problem
In small-to-midsize discrete and process manufacturing plants, maintenance teams face severe information fragmentation:
- OEM manuals sit in nested PDF folders or physical binders.
- Historical breakdowns live in spreadsheets, shift handoff emails, or tribal knowledge.
- Sensor exports (vibration, temperature, pressure, current, RPM) arrive as ad-hoc CSVs analyzed manually or ignored until failure.
- Work order descriptions and actual root causes are logged inconsistently, preventing cross-incident learning.

**Operational consequences:**
1. High Mean Time to Diagnose (MTTD) and Mean Time to Repair (MTTR).
2. Repeated troubleshooting of recurring failure modes.
3. Unplanned downtime and reactive firefighting.
4. Loss of institutional knowledge when senior technicians retire or change shifts.
5. Inconsistent audit trails for safety, quality, and warranty claims.

### 1.3 Target Users & Personas

| Role | Code | Primary Goals | Key Workflows |
| :--- | :--- | :--- | :--- |
| **Organization Administrator** | `org_admin` | Configure tenant, manage users & permissions, govern data & AI usage | Invite members, assign roles, manage org settings, audit activity, inspect cost/usage metrics |
| **Maintenance Engineer** | `maintenance_engineer` | Diagnose anomalies, verify root causes, plan corrective work | Query manuals via Copilot, run LangGraph investigations, analyze sensor CSVs, approve/reject AI-proposed work orders, link incidents |
| **Maintenance Technician** | `maintenance_technician` | Execute repairs clearly and log accurate findings | View assigned work orders, update status, upload repair photos/reports, record actual root cause & corrective action |
| **Plant Manager** | `plant_manager` | Track plant reliability, downtime, and maintenance throughput | Monitor executive dashboard, review critical incidents, inspect MTTR/completion/downtime analytics, export reports |

### 1.4 Core Value Proposition (FDE Framing)
- **What workflow it replaces:** Manual cross-referencing of PDF manuals + Excel sensor dumps + ad-hoc incident logs during machine anomalies.
- **Required customer data:** Equipment registry (can be imported or entered manually), technical manuals/SOPs (PDF/DOCX/TXT/XLSX/CSV), sensor exports (CSV with timestamp + measurement columns), and historical incident notes.
- **Failure fallback:** If evidence is weak or an LLM/retrieval service fails, the platform degrades explicitly to deterministic sensor analytics, direct document search, and clear "insufficient evidence" messages rather than fabricating diagnoses.
- **Success metrics:**
  - *Technical:* Recall@5, Precision@5, MRR, NDCG@10, Citation Accuracy, Faithfulness, Agent Task Completion Rate, Invalid Tool Call Rate, P95 API latency, cost per investigation.
  - *Business:* Reduction in time-to-locate relevant manual procedure, reduction in incident investigation time, work order completion cycle time, repeat-incident rate, weekly active pilot users.

---

## 2. Core User Journeys

1. **Onboarding Journey (Org Admin):** Register → verify email (MVP: token/local console adapter) → create Organization → invite Engineer & Technician → register initial equipment → upload equipment manuals → confirm ingestion status reaches `indexed`.
2. **Ad-Hoc Troubleshooting Journey (Engineer):** Select Machine `M-102` → open AI Copilot → ask *"What does the manual say about excessive radial vibration above 7 mm/s?"* → receive grounded response distinguishing Verified Facts, Historical Observations, Hypotheses, and Recommended Steps, with clickable document/page citations.
3. **Full Investigation & HITL Workflow Journey (Engineer → Technician):** Upload sensor CSV for `M-102` → run Investigation → LangGraph executes Supervisor → Retrieval + Python Sensor Analytics (parallel) → Diagnostic → Evidence Verifier → Recommendation → pauses at **Human Approval Interrupt** → Engineer reviews evidence and clicks **Approve Work Order** (or edits/rejects) → system idempotently creates Incident + Work Order + assigns Technician → Technician executes repair, uploads report, logs actual root cause → closes Work Order → resolves Incident → Dashboard & Analytics update from live DB records.
4. **Oversight Journey (Plant Manager):** Review Dashboard KPIs → filter Critical incidents → inspect downtime trend and repeat-failure breakdown → export CSV/PDF summary report.

---

## 3. Functional Requirements Specification

Requirement priority labels: **MVP** (Phases 1–6/7 core), **P1** (Phase 7–8 polish), **FUTURE** (Post-MVP).

### 3.1 Authentication, Organizations & RBAC (`AUTH`)
| ID | Requirement | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| AUTH-01 | User registration & login with email/password | MVP | Passwords hashed with Argon2id (never plaintext). JWT access token (short TTL, e.g., 15 min) + refresh token rotation stored securely (`HttpOnly`, `SameSite=Lax` cookie or hashed server-side session token). |
| AUTH-02 | Logout & session revocation | MVP | Refresh token hash revoked in DB; subsequent refresh attempts return `401`. |
| AUTH-03 | Password reset flow | MVP | Time-limited single-use hashed token generated; email adapter logs/sends link; old refresh tokens revoked upon reset. |
| AUTH-04 | Organization creation & switching | MVP | Every user belongs to 1+ orgs via `organization_members`. Creator becomes `org_admin`. Active org context validated server-side on every request. |
| AUTH-05 | Member invitations & role management | MVP | `org_admin` can invite by email with role, change roles, or deactivate members. Cannot remove/demote the last active `org_admin`. |
| AUTH-06 | Strict tenant data isolation | MVP | Every tenant-owned query scopes by `organization_id` derived from authenticated membership—never blindly from request body. Cross-tenant ID lookups return `404` or `403`. |
| AUTH-07 | User profile management | MVP | Update display name, avatar metadata, password; view org membership and role. |
| AUTH-08 | Audit logging for sensitive actions | MVP | Log login, role changes, document delete, workflow approval/rejection, work order create/close, exports with actor, org, entity, diff, timestamp, and request ID. |

### 3.2 Dashboard (`DASH`)
| ID | Requirement | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| DASH-01 | Live KPI summary cards | MVP | Total equipment, healthy count, attention/warning count, critical incidents, open work orders, completed work orders—computed via live SQL aggregates. |
| DASH-02 | Recent alerts & maintenance activity feed | MVP | Latest incidents, anomalies, and work order state transitions scoped to org. |
| DASH-03 | Downtime & equipment health trends | MVP | Time-series charts (Recharts) grouped by day/week over selectable range (7d/30d/90d) derived from real DB records. |
| DASH-04 | Loading, empty, and error states | MVP | Skeleton loaders, actionable empty state CTAs (e.g., "Register your first machine"), and non-silent error banners with retry. |

### 3.3 Equipment Management (`EQP`)
| ID | Requirement | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| EQP-01 | CRUD & archive equipment | MVP | Unique `(organization_id, equipment_code)` constraint. Soft-archive preserves incident/work order history. |
| EQP-02 | Equipment profile attributes | MVP | Code, name, category/type, manufacturer, model, serial number, location, installation date, status (`healthy`, `attention`, `critical`, `maintenance`, `archived`), operating parameters (JSONB with validated schema units). |
| EQP-03 | Sensor definition registry | MVP | Register expected sensor channels per machine (e.g., `vibration_rms` in `mm/s`, warning/critical thresholds). |
| EQP-04 | Equipment 360° profile view | MVP | Tabs showing Overview, Linked Documents, Sensor Datasets & Trends, Historical Incidents, Maintenance Work Orders. |
| EQP-05 | Search, filter, sort, pagination | MVP | Filter by status, category, location; server-side pagination with max page size cap (100). |

### 3.4 Knowledge Base & Document Intelligence (`DOC`)
| ID | Requirement | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| DOC-01 | Multi-format file upload | MVP | Support PDF, TXT, CSV, XLSX, DOCX. Validate extension, MIME type / magic bytes, and size limit (default 25 MB). |
| DOC-02 | Secure external file storage | MVP | Store files via `ObjectStorageBackend` abstraction (local volume in dev, S3-compatible / Cloudflare R2 in prod). Never store binaries in Postgres. |
| DOC-03 | Asynchronous ingestion pipeline | MVP | Validate → Store → Parse/Extract text & tables → Normalize → Chunk (configurable size/overlap) → Embed → Upsert Qdrant + Postgres chunk records → Mark `indexed`. |
| DOC-04 | Observability & retry on ingestion | MVP | Explicit statuses: `uploaded`, `queued`, `parsing`, `chunking`, `embedding`, `indexed`, `failed`. Store error reason & retry count; manual retry button. |
| DOC-05 | Equipment association, category & versioning | MVP | Link doc to optional `equipment_id`, category (`manual`, `sop`, `incident_report`, `inspection`, `spec_sheet`, `other`), and version number (`document_versions`). |
| DOC-06 | Clean deletion & re-indexing | MVP | Deleting a doc removes Qdrant vectors by `(organization_id, document_id)` filter, updates Postgres metadata, and deletes object storage blob (atomic/compensating cleanup). Re-index replaces old version vectors safely. |
| DOC-07 | Full-text & semantic document search | MVP | Users can search directly across Knowledge Base with filters (equipment, category, status). |

### 3.5 Advanced RAG Engine (`RAG`)
| ID | Requirement | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| RAG-01 | Hybrid retrieval (Dense + BM25) | MVP | Combine Qdrant semantic vector search with PostgreSQL full-text / BM25 lexical search using Reciprocal Rank Fusion (RRF). |
| RAG-02 | Query preprocessing & optional rewrite | MVP | Normalize query, classify intent (manual lookup vs. incident history vs. spec lookup vs. sensor query), rewrite ambiguous follow-ups using conversation context. |
| RAG-03 | Mandatory metadata pre-filtering | MVP | Always apply `organization_id` filter before ranking; optionally filter by `equipment_id`, `category`, `is_latest_version`. |
| RAG-04 | Reranking stage | MVP | Cross-encoder / lightweight API or local reranker interface (pluggable: `CrossEncoder` / FlashRank / LLM-free fallback RRF) over top-N candidates down to top-K. |
| RAG-05 | Citation generation & sufficiency check | MVP | Every claim cites `[document_name, p.X, chunk_id]`. If max relevance score / evidence coverage is below threshold, return explicit insufficient-evidence indicator. |
| RAG-06 | Retrieval evaluation harness | MVP | Evaluation script computing Recall@K, Precision@K, MRR, NDCG@K across golden QA dataset with config comparison (chunk size, dense-only vs. hybrid vs. hybrid+rerank). |
| RAG-07 | Contextual chunk enrichment | P1 | Optionally prepend document/section header context to chunks before embedding (configurable flag, evaluated against baseline). |

### 3.6 AI Copilot (`CHAT`)
| ID | Requirement | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| CHAT-01 | Persistent multi-turn conversations | MVP | Conversations stored in Postgres with auto-generated title, optional `equipment_id` context, pagination, rename, and delete. |
| CHAT-02 | Streaming responses (SSE) | MVP | Stream tokens/events (`token`, `status`, `citation`, `done`, `error`) over Server-Sent Events with graceful cancellation. |
| CHAT-03 | Epistemic separation in answers | MVP | Responses clearly separate: **Verified Facts** (cited), **Historical Observations**, **Hypotheses**, and **Recommended Next Steps**. |
| CHAT-04 | File attachment in chat | MVP | Attach CSV sensor file or reference document to a conversation; routes into ingestion/analytics pipeline securely. |
| CHAT-05 | Explicit error & fallback surfacing | MVP | Clear messages for rate limits, provider timeouts, insufficient evidence, or missing sensor columns. Never fabricate answers. |

### 3.7 LangGraph Investigation Engine (`AGNT`)
| ID | Requirement | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| AGNT-01 | Stateful investigation graph | MVP | Nodes: `supervisor`, `retrieval`, `sensor_analysis`, `diagnostic`, `evidence_verifier`, `recommendation`, `human_approval`, `action_executor`, `persist_result`. |
| AGNT-02 | Persistent checkpointing | MVP | PostgreSQL-backed LangGraph checkpointer (`AsyncPostgresSaver`) keyed by `(organization_id, thread_id)`. Survives server restarts. |
| AGNT-03 | Human-in-the-loop interrupt & resume | MVP | Graph suspends before `action_executor` via `interrupt()`. Authorized user approves, modifies, or rejects via API; workflow resumes cleanly. |
| AGNT-04 | Idempotent write execution | MVP | `action_executor` checks `idempotency_key` in DB so retries/double-clicks never create duplicate work orders or incidents. |
| AGNT-05 | Loop caps, timeouts & retry policies | MVP | Max graph steps (e.g., 12), max verification revision loops (e.g., 2), per-node timeouts, structured failure state recovery. |
| AGNT-06 | Full execution tracing | MVP | Every node execution logged to `agent_executions` (duration, status, token usage, prompt version, tool calls, fallback flag) and optionally LangSmith. |

### 3.8 Sensor Data Analytics & Predictive Maintenance (`SENS`)
| ID | Requirement | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| SENS-01 | Deterministic CSV ingestion & validation | MVP | Pandas/NumPy pipeline validating required timestamp + numeric columns, encoding, duplicates, missing values, units, and data types. Zero LLM math. |
| SENS-02 | Statistical summaries & rolling features | MVP | Min, max, mean, std, median, percentiles, skewness, rolling mean/std, linear trend slope, delta vs. baseline window. |
| SENS-03 | Multi-method anomaly detection | MVP | Z-score, IQR outlier detection, and scikit-learn `IsolationForest` producing timestamped anomaly records, severity, and contributing sensors. |
| SENS-04 | Data quality reporting | MVP | Explicitly report missing ratio, duplicate timestamps, irregular sampling intervals, constant sensors, and dropped rows. |
| SENS-05 | Modular fault classification | P1 | Rule-based + scikit-learn classifier mapping anomaly patterns to categories (excessive vibration, overheating, abnormal pressure, electrical irregularity, bearing anomaly) with explicit `label_source` (`synthetic_demo`, `heuristic`, `verified_real`). |
| SENS-06 | Interactive visualization data | MVP | Downsampled time-series endpoints with anomaly overlay markers for Recharts. |
| SENS-07 | Experimental RUL estimation | FUTURE/P1 | Separate experimental module using NASA C-MAPSS benchmark data, reporting MAE/RMSE/NASA score and an explicit disclaimer that estimates are experimental. |

### 3.9 Incident Management (`INC`)
| ID | Requirement | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| INC-01 | Full incident lifecycle | MVP | Enforced state machine: `open` → `investigating` → `awaiting_approval` → `in_progress` → `resolved` → `closed` (with documented reopen transition). |
| INC-02 | Linked evidence & diagnostics | MVP | Attach documents/citations, sensor `analysis_results`, and structured diagnostic hypotheses to an incident. |
| INC-03 | Root cause & corrective action capture | MVP | Required fields before transitioning to `resolved`/`closed` to build verified organizational knowledge. |
| INC-04 | Incident report generation | MVP | Generate structured downloadable PDF/CSV incident summary from actual DB records. |

### 3.10 Maintenance Work Orders (`WO`)
| ID | Requirement | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| WO-01 | CRUD & incident linkage | MVP | Create manually or via approved AI recommendation. Link optional `incident_id` and mandatory `equipment_id`. |
| WO-02 | Assignment, priority & due dates | MVP | Assign to `maintenance_technician` within the same org; priorities (`low`, `medium`, `high`, `critical`); track overdue status dynamically. |
| WO-03 | Technician execution workflow | MVP | Status transitions (`pending` → `assigned` → `in_progress` → `completed` / `cancelled`), repair notes, actual root cause, completion timestamp, and uploaded repair reports. |
| WO-04 | Human approval gate for AI-created WOs | MVP | AI never directly creates active assigned work orders without recorded `approvals` row from an authorized role (`maintenance_engineer`, `plant_manager`, `org_admin`). |

### 3.11 Analytics, Reporting & Evaluation (`ANL` / `EVAL`)
| ID | Requirement | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| ANL-01 | Operational BI metrics | MVP | Equipment downtime, incident frequency/severity distribution, WO completion rate, overdue count, repeat-failure ranking, technician workload. |
| ANL-02 | CSV & PDF exports | MVP | Authenticated, org-scoped export endpoints streaming real query results; large exports run as background jobs. |
| EVAL-01 | AI observability dashboard | P1 | View trace summary, token usage, estimated API cost, latency breakdown, prompt versions, fallback count, and error rates per org. |
| EVAL-02 | RAG & Agent eval suite | P1 | Automated CLI + UI summary comparing evaluation runs (Recall@K, Faithfulness, Citation Accuracy, Tool Selection Accuracy, Task Completion, Human Intervention Rate). |

---

## 4. Non-Functional Requirements Specification

| Category | Requirement | Target / Measurement |
| :--- | :--- | :--- |
| **Performance** | Standard CRUD API latency | P95 < 300 ms (excl. cold start on free-tier hosting) |
| **Performance** | Hybrid RAG retrieval latency | P95 < 1.5 s (vector + BM25 + fusion + rerank) |
| **Performance** | Copilot time-to-first-token (TTFT) | P95 < 2.5 s (warm backend + Gemini Flash) |
| **Performance** | Async doc ingestion (20-page PDF) | < 45 s end-to-end in background worker |
| **Availability & Resilience** | Graceful degradation | LLM outage keeps CRUD, dashboard, docs, and sensor math operational; Qdrant outage falls back to BM25 search with clear warning banner |
| **Security & Isolation** | Multi-tenant isolation | Zero cross-tenant reads/writes verified by automated negative tests across SQL, Qdrant, Redis cache, and object storage |
| **Scalability** | Stateless API tier | Horizontal scaling ready (no in-memory sessions or LangGraph MemorySaver in prod); connection pooling configured |
| **Pagination & Bounds** | Query safety | Every list endpoint paginated (default 20, max 100); sensor chart responses downsampled (max 2,000 points per series) |
| **Observability** | Structured telemetry | JSON structured logs with `request_id`, `organization_id`, `user_id` (no secrets/PII/doc text), OpenTelemetry spans, LangSmith tracing |
| **Maintainability** | Code & schema discipline | Modular monolith boundaries, 100% Alembic-managed DB migrations, Pydantic v2 validation, strict TypeScript (`strict: true`) |
| **Accessibility** | UI usability | Semantic HTML, keyboard navigation, ARIA labels, WCAG AA contrast targets |
| **Portability** | Local reproducibility | Single `docker compose up` brings up PostgreSQL, Qdrant, Redis, Backend, Worker, and Frontend |

---

## 5. MVP vs. Post-MVP vs. Future Feature Breakdown

| Area | MVP (Phases 1–6) | Post-MVP / Hardening (Phases 7–8) | Future Commercial Roadmap (Phase 9+) |
| :--- | :--- | :--- | :--- |
| **Auth & Orgs** | Register/login/logout, password reset, org create/invite, 4-role RBAC, audit log | Rate limiting tuning, email provider (Resend/SMTP), session management UI | SSO / SAML / OIDC, SCIM provisioning |
| **Equipment & Docs** | Equipment CRUD + 360° view, PDF/TXT/CSV/XLSX/DOCX ingestion, versioning, status tracking | Contextual retrieval toggle, PDF table OCR improvements, S3/R2 signed URLs | Direct SharePoint / Google Drive / Box connectors |
| **RAG & Copilot** | Hybrid search (Qdrant + BM25 + RRF), pluggable reranker, citations, SSE chat, epistemic separation | RAGAS/custom automated eval dashboard, prompt A/B regression CI | Multi-language manuals, diagram/image multimodal RAG |
| **LangGraph** | Full 9-node graph, Postgres checkpointer, HITL interrupt/resume, idempotent WO creation | Advanced retry/recovery UI, cost budgets per org, fallback policy controls | Configurable org-specific SOP workflow builder |
| **Sensor Analytics** | CSV upload, validation, Z-score, IQR, IsolationForest, rolling stats, trend & charts | Modular fault classifier (labeled synthetic vs. real), experimental NASA C-MAPSS RUL notebook/endpoint | Live MQTT / OPC-UA / IoT Hub streaming ingestion |
| **Operations & BI** | Incident lifecycle, WO lifecycle, technician completion notes, KPI dashboard, CSV/PDF reports | In-app notifications, email alerts, scheduled weekly summary reports | ERP/CMMS bi-directional sync (SAP PM, Maximo, UpKeep), spare-parts inventory |
| **AI Platform** | Model abstraction (Gemini primary + OpenAI/Anthropic adapters), prompt registry, structured outputs | LangSmith + OpenTelemetry + Redis tenant-safe caching | MCP Server exposing authorized read/draft OpsPilot tools |

---

## 6. Initial Dataset Strategy

To avoid fabricating customer results or conflating unrelated industrial domains, OpsPilot AI separates data into three strictly labeled tiers:

### 6.1 Tier 1 — Labeled Synthetic Demonstration Plant (`datasets/synthetic/`)
Created by a deterministic seed script (`scripts/seed_demo.py`) for an imaginary mid-size packaging & processing plant: **"Apex Industrial Manufacturing (Demo Org)"**.
- **Equipment (6 assets):** Centrifugal Pump `P-101`, Induction Motor `M-102`, Rotary Air Compressor `C-201`, Hydraulic Press `HP-301`, CNC Spindle `CNC-401`, Cooling Tower Fan `CT-501`.
- **Technical Manuals (synthetic PDF/TXT/DOCX):** Operating limits, vibration ISO 10816/20816 guidance thresholds, lubrication intervals, bearing replacement SOPs, electrical troubleshooting checklists. Marked `is_synthetic: true`.
- **Sensor CSVs:** Realistic hourly/minute-level synthetic series with injected anomalies (bearing vibration drift, thermal spike, pressure drop, current imbalance) plus deliberate data-quality test files (missing values, duplicate timestamps, wrong headers).
- **Historical Incidents & Work Orders:** 12–15 past incidents across severities and statuses so dashboards, repeat-failure charts, and incident-history retrieval work immediately after seeding.
- **Labeling Rule:** Every seeded demo record displays a subtle `"Demo Data"` badge in UI and stores `data_origin = 'synthetic_demo'` in DB.

### 6.2 Tier 2 — Real Public Industrial Datasets (`datasets/public/`)
Used solely for benchmarking algorithms and *never* misrepresented as Apex plant failures:
1. **NASA IMS Bearing Dataset** (Run-to-failure vibration data) — Used in Phase 5 to validate vibration feature extraction (RMS, kurtosis, crest factor, trend slope) and unsupervised anomaly detection (`IsolationForest`, Z-score, IQR) on real mechanical degradation.
2. **NASA C-MAPSS Turbofan Engine Degradation Dataset** — Used *exclusively* in the separate **Experimental RUL module** (clearly labeled as *aircraft turbofan benchmark data*, not factory pump/motor data) to evaluate regression pipelines (RMSE, MAE, asymmetric NASA scoring).
3. **AI4I 2020 Predictive Maintenance Dataset** (UCI) — Optional benchmark for tabular fault classification experiments (explicitly documented as a synthetic-physics benchmark dataset).

### 6.3 Tier 3 — Custom RAG Evaluation Dataset (`datasets/evaluation/`)
A versioned JSONL benchmark containing 40–60 curated questions over the synthetic manuals + historical incidents:
- Direct factual lookup questions (exact spec/threshold).
- Multi-hop / synthesis questions (combine manual + prior incident).
- Equipment-filtered disambiguation questions (`P-101` vs `M-102`).
- Unanswerable / out-of-scope questions (must trigger explicit "insufficient evidence" rather than hallucination).
- Adversarial prompt-injection documents (must be ignored as untrusted data).

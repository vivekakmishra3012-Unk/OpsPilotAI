# OpsPilot AI — Database Schema & Data Architecture

**Document Version:** 1.0 (Phase 0)  
**Status:** Draft for Review  
**Last Updated:** 2026-12-20

---

## 1. Storage Responsibilities

| Store | Role | Source of Truth? |
| :--- | :--- | :--- |
| **PostgreSQL 16** | All business entities, auth/RBAC, chunk metadata + `tsvector` FTS lexical search, approvals, audit logs, LangGraph checkpoints | **Yes** |
| **Qdrant** | Dense vector embeddings + indexed tenant/equipment payload metadata for semantic search | No (rebuildable from Postgres + Object Storage) |
| **Redis 7** | Celery job broker/result backend, tenant-scoped caches, sliding-window rate limits | No (ephemeral) |
| **Object Storage** (Local / R2 / S3) | Raw uploaded PDFs, DOCX, CSVs, XLSX, repair reports, exported PDFs | Yes for raw binaries |

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERS : has
    USERS ||--o{ ORGANIZATION_MEMBERS : joins
    ROLES ||--o{ ORGANIZATION_MEMBERS : assigns
    USERS ||--o{ REFRESH_SESSIONS : owns
    ORGANIZATIONS ||--o{ INVITATIONS : sends

    ORGANIZATIONS ||--o{ EQUIPMENT : owns
    EQUIPMENT ||--o{ EQUIPMENT_SENSORS : monitors
    ORGANIZATIONS ||--o{ DOCUMENTS : owns
    EQUIPMENT |o--o{ DOCUMENTS : relates_to
    DOCUMENTS ||--o{ DOCUMENT_VERSIONS : versions
    DOCUMENT_VERSIONS ||--o{ DOCUMENT_CHUNKS_METADATA : chunks

    ORGANIZATIONS ||--o{ CONVERSATIONS : owns
    USERS ||--o{ CONVERSATIONS : starts
    EQUIPMENT |o--o{ CONVERSATIONS : scopes
    CONVERSATIONS ||--o{ MESSAGES : contains

    ORGANIZATIONS ||--o{ SENSOR_DATASETS : owns
    EQUIPMENT ||--o{ SENSOR_DATASETS : measures
    SENSOR_DATASETS ||--o{ ANALYSIS_RESULTS : produces

    ORGANIZATIONS ||--o{ INCIDENTS : tracks
    EQUIPMENT ||--o{ INCIDENTS : affects
    INCIDENTS ||--o{ INCIDENT_EVIDENCE : cites
    ANALYSIS_RESULTS |o--o{ INCIDENT_EVIDENCE : supports
    DOCUMENTS |o--o{ INCIDENT_EVIDENCE : references

    ORGANIZATIONS ||--o{ WORK_ORDERS : owns
    EQUIPMENT ||--o{ WORK_ORDERS : targets
    INCIDENTS |o--o{ WORK_ORDERS : spawns
    WORK_ORDERS ||--o{ WORK_ORDER_ASSIGNMENTS : assigns
    USERS ||--o{ WORK_ORDER_ASSIGNMENTS : executes

    ORGANIZATIONS ||--o{ AGENT_EXECUTIONS : logs
    AGENT_EXECUTIONS ||--o{ APPROVALS : requests
    ORGANIZATIONS ||--o{ NOTIFICATIONS : delivers
    ORGANIZATIONS ||--o{ AUDIT_LOGS : records
```

---

## 3. Initial Normalized PostgreSQL Schema Specification

All primary keys use `UUID` (`gen_random_uuid()`). All timestamps use `TIMESTAMPTZ` in UTC (`created_at`, `updated_at`). Tenant-scoped tables **always** carry `organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE` and composite indexes leading with `organization_id`.

### 3.1 Identity, Tenancy & Access Control

```sql
CREATE TABLE organizations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            VARCHAR(200) NOT NULL,
    slug            VARCHAR(100) NOT NULL UNIQUE,
    industry        VARCHAR(100),
    timezone        VARCHAR(64) NOT NULL DEFAULT 'UTC',
    settings        JSONB NOT NULL DEFAULT '{}'::jsonb, -- Org config (retention, thresholds, default LLM policy)
    is_demo         BOOLEAN NOT NULL DEFAULT FALSE,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           VARCHAR(320) NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL, -- Argon2id hash
    full_name       VARCHAR(200) NOT NULL,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    is_email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    last_login_at   TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE roles (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code            VARCHAR(50) NOT NULL UNIQUE, -- org_admin, maintenance_engineer, maintenance_technician, plant_manager
    name            VARCHAR(100) NOT NULL,
    description     TEXT,
    permissions     JSONB NOT NULL DEFAULT '[]'::jsonb -- Canonical permission strings
);

CREATE TABLE organization_members (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role_id         UUID NOT NULL REFERENCES roles(id),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    joined_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, user_id)
);
CREATE INDEX idx_org_members_user ON organization_members(user_id);

CREATE TABLE invitations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email           VARCHAR(320) NOT NULL,
    role_id         UUID NOT NULL REFERENCES roles(id),
    token_hash      VARCHAR(128) NOT NULL UNIQUE,
    invited_by      UUID NOT NULL REFERENCES users(id),
    expires_at      TIMESTAMPTZ NOT NULL,
    accepted_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE refresh_sessions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash      VARCHAR(128) NOT NULL UNIQUE,
    expires_at      TIMESTAMPTZ NOT NULL,
    revoked_at      TIMESTAMPTZ,
    user_agent      VARCHAR(512),
    ip_address      INET,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_refresh_sessions_user ON refresh_sessions(user_id) WHERE revoked_at IS NULL;

CREATE TABLE password_reset_tokens (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash      VARCHAR(128) NOT NULL UNIQUE,
    expires_at      TIMESTAMPTZ NOT NULL,
    used_at         TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

### 3.2 Equipment & Sensors

```sql
CREATE TABLE equipment (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    equipment_code  VARCHAR(64) NOT NULL, -- e.g. M-102, P-101
    name            VARCHAR(200) NOT NULL,
    category        VARCHAR(100) NOT NULL, -- pump, motor, compressor, cnc, press, hvac
    manufacturer    VARCHAR(150),
    model           VARCHAR(150),
    serial_number   VARCHAR(150),
    location        VARCHAR(200),
    installation_date DATE,
    status          VARCHAR(32) NOT NULL DEFAULT 'healthy'
                    CHECK (status IN ('healthy', 'attention', 'critical', 'maintenance', 'archived')),
    operating_parameters JSONB NOT NULL DEFAULT '{}'::jsonb, -- Flexible specs (rated_rpm, max_temp_c, voltage)
    data_origin     VARCHAR(32) NOT NULL DEFAULT 'user_created'
                    CHECK (data_origin IN ('user_created', 'synthetic_demo', 'imported')),
    archived_at     TIMESTAMPTZ,
    created_by      UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, equipment_code)
);
CREATE INDEX idx_equipment_org_status ON equipment(organization_id, status) WHERE archived_at IS NULL;

CREATE TABLE equipment_sensors (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    equipment_id    UUID NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    sensor_key      VARCHAR(100) NOT NULL, -- e.g. vibration_rms, bearing_temp_c
    display_name    VARCHAR(150) NOT NULL,
    unit            VARCHAR(32) NOT NULL,  -- mm/s, C, bar, rpm, A, V, %
    warning_min     DOUBLE PRECISION,
    warning_max     DOUBLE PRECISION,
    critical_min    DOUBLE PRECISION,
    critical_max    DOUBLE PRECISION,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (equipment_id, sensor_key)
);
```

### 3.3 Knowledge Base & RAG Chunk Metadata

```sql
CREATE TABLE documents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    equipment_id    UUID REFERENCES equipment(id) ON DELETE SET NULL,
    title           VARCHAR(300) NOT NULL,
    category        VARCHAR(50) NOT NULL
                    CHECK (category IN ('manual', 'sop', 'incident_report', 'inspection', 'spec_sheet', 'other')),
    latest_version_number INT NOT NULL DEFAULT 1,
    data_origin     VARCHAR(32) NOT NULL DEFAULT 'user_uploaded'
                    CHECK (data_origin IN ('user_uploaded', 'synthetic_demo', 'repair_report')),
    deleted_at      TIMESTAMPTZ,
    created_by      UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_documents_org_eq ON documents(organization_id, equipment_id) WHERE deleted_at IS NULL;

CREATE TABLE document_versions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    document_id     UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    version_number  INT NOT NULL,
    file_name       VARCHAR(300) NOT NULL,
    file_ext        VARCHAR(16) NOT NULL,
    mime_type       VARCHAR(128) NOT NULL,
    file_size_bytes BIGINT NOT NULL,
    file_sha256     VARCHAR(64) NOT NULL,
    storage_key     VARCHAR(512) NOT NULL, -- Object storage key (never public URL)
    status          VARCHAR(32) NOT NULL DEFAULT 'uploaded'
                    CHECK (status IN ('uploaded', 'queued', 'parsing', 'chunking', 'embedding', 'indexed', 'failed')),
    error_message   TEXT,
    retry_count     INT NOT NULL DEFAULT 0,
    chunk_count     INT NOT NULL DEFAULT 0,
    embedding_model VARCHAR(150),
    is_latest       BOOLEAN NOT NULL DEFAULT FALSE,
    indexed_at      TIMESTAMPTZ,
    uploaded_by     UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (document_id, version_number)
);
CREATE INDEX idx_doc_versions_org_status ON document_versions(organization_id, status);

CREATE TABLE document_chunks_metadata (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id     UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    document_id         UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    document_version_id UUID NOT NULL REFERENCES document_versions(id) ON DELETE CASCADE,
    equipment_id        UUID REFERENCES equipment(id) ON DELETE SET NULL,
    category            VARCHAR(50) NOT NULL,
    chunk_index         INT NOT NULL,
    page_number         INT,
    section_heading     VARCHAR(300),
    content             TEXT NOT NULL,
    content_hash        VARCHAR(64) NOT NULL,
    token_count         INT NOT NULL,
    is_latest_version   BOOLEAN NOT NULL DEFAULT FALSE,
    search_tsv          TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', coalesce(section_heading, '') || ' ' || content)) STORED,
    qdrant_point_id     UUID NOT NULL UNIQUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_chunks_org_latest ON document_chunks_metadata(organization_id, is_latest_version, equipment_id);
CREATE INDEX idx_chunks_fts_gin ON document_chunks_metadata USING GIN (search_tsv);
CREATE UNIQUE INDEX idx_chunks_dedup ON document_chunks_metadata(document_version_id, content_hash);
```

### 3.4 Conversations & AI Copilot

```sql
CREATE TABLE conversations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    equipment_id    UUID REFERENCES equipment(id) ON DELETE SET NULL,
    title           VARCHAR(250) NOT NULL DEFAULT 'New Conversation',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_conversations_org_user ON conversations(organization_id, user_id, updated_at DESC);

CREATE TABLE messages (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id     UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    conversation_id     UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role                VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content             TEXT NOT NULL,
    structured_payload  JSONB, -- Epistemic blocks (verified_facts, hypotheses, next_steps, citations)
    agent_execution_id  UUID,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_messages_conv_time ON messages(conversation_id, created_at ASC);
```

### 3.5 Sensor Datasets & Analytics

```sql
CREATE TABLE sensor_datasets (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    equipment_id    UUID NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    name            VARCHAR(250) NOT NULL,
    storage_key     VARCHAR(512) NOT NULL,
    row_count       INT,
    columns_schema  JSONB NOT NULL DEFAULT '{}'::jsonb, -- Detected numeric/time columns & units
    time_range_start TIMESTAMPTZ,
    time_range_end   TIMESTAMPTZ,
    status          VARCHAR(32) NOT NULL DEFAULT 'uploaded'
                    CHECK (status IN ('uploaded', 'queued', 'validating', 'analyzing', 'completed', 'failed')),
    quality_report  JSONB, -- Missing ratio, duplicates, dropped rows, irregular sampling warnings
    error_message   TEXT,
    data_origin     VARCHAR(32) NOT NULL DEFAULT 'user_uploaded'
                    CHECK (data_origin IN ('user_uploaded', 'synthetic_demo', 'public_benchmark')),
    uploaded_by     UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_sensor_datasets_org_eq ON sensor_datasets(organization_id, equipment_id, created_at DESC);

CREATE TABLE analysis_results (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id     UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    sensor_dataset_id   UUID NOT NULL REFERENCES sensor_datasets(id) ON DELETE CASCADE,
    equipment_id        UUID NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    method              VARCHAR(64) NOT NULL, -- zscore, iqr, isolation_forest, composite, rul_experimental
    summary_stats       JSONB NOT NULL,
    anomalies           JSONB NOT NULL DEFAULT '[]'::jsonb, -- Timestamped anomaly records
    anomaly_count       INT NOT NULL DEFAULT 0,
    fault_predictions   JSONB, -- Optional fault classification + label_source flag
    trend_observations  JSONB,
    is_experimental     BOOLEAN NOT NULL DEFAULT FALSE,
    execution_ms        INT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_analysis_results_dataset ON analysis_results(sensor_dataset_id);
```

### 3.6 Incidents, Evidence, Work Orders & Approvals

```sql
CREATE TABLE incidents (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id     UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    equipment_id        UUID NOT NULL REFERENCES equipment(id) ON DELETE RESTRICT,
    incident_code       VARCHAR(64) NOT NULL, -- e.g. INC-2026-0042
    title               VARCHAR(300) NOT NULL,
    description         TEXT NOT NULL,
    severity            VARCHAR(20) NOT NULL CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    status              VARCHAR(32) NOT NULL DEFAULT 'open'
                        CHECK (status IN ('open', 'investigating', 'awaiting_approval', 'in_progress', 'resolved', 'closed')),
    diagnostic_summary  JSONB,
    root_cause          TEXT,
    corrective_action   TEXT,
    downtime_minutes    INT NOT NULL DEFAULT 0 CHECK (downtime_minutes >= 0),
    occurred_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at         TIMESTAMPTZ,
    closed_at           TIMESTAMPTZ,
    idempotency_key     VARCHAR(128),
    data_origin         VARCHAR(32) NOT NULL DEFAULT 'user_created',
    created_by          UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, incident_code)
);
CREATE UNIQUE INDEX idx_incidents_idem ON incidents(organization_id, idempotency_key) WHERE idempotency_key IS NOT NULL;
CREATE INDEX idx_incidents_org_status_sev ON incidents(organization_id, status, severity, occurred_at DESC);

CREATE TABLE incident_evidence (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id     UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    incident_id         UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    evidence_type       VARCHAR(32) NOT NULL CHECK (evidence_type IN ('document_chunk', 'sensor_analysis', 'note')),
    document_id         UUID REFERENCES documents(id) ON DELETE SET NULL,
    chunk_id            UUID REFERENCES document_chunks_metadata(id) ON DELETE SET NULL,
    analysis_result_id  UUID REFERENCES analysis_results(id) ON DELETE SET NULL,
    excerpt             TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE work_orders (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id     UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    equipment_id        UUID NOT NULL REFERENCES equipment(id) ON DELETE RESTRICT,
    incident_id         UUID REFERENCES incidents(id) ON DELETE SET NULL,
    work_order_code     VARCHAR(64) NOT NULL, -- e.g. WO-2026-0108
    title               VARCHAR(300) NOT NULL,
    description         TEXT NOT NULL,
    priority            VARCHAR(20) NOT NULL CHECK (priority IN ('low', 'medium', 'high', 'critical')),
    status              VARCHAR(32) NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'assigned', 'in_progress', 'completed', 'cancelled')),
    due_date            TIMESTAMPTZ,
    work_performed      TEXT,
    actual_root_cause   TEXT,
    repair_report_key   VARCHAR(512), -- Object storage key
    ai_generated        BOOLEAN NOT NULL DEFAULT FALSE,
    completed_at        TIMESTAMPTZ,
    idempotency_key     VARCHAR(128),
    data_origin         VARCHAR(32) NOT NULL DEFAULT 'user_created',
    created_by          UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, work_order_code)
);
CREATE UNIQUE INDEX idx_wo_idem ON work_orders(organization_id, idempotency_key) WHERE idempotency_key IS NOT NULL;
CREATE INDEX idx_wo_org_status_due ON work_orders(organization_id, status, due_date);

CREATE TABLE work_order_assignments (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    work_order_id   UUID NOT NULL REFERENCES work_orders(id) ON DELETE CASCADE,
    assignee_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    assigned_by     UUID REFERENCES users(id) ON DELETE SET NULL,
    assigned_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (work_order_id, assignee_id)
);
```

### 3.7 Agent Executions, Approvals, Notifications & Audit Logs

```sql
CREATE TABLE agent_executions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id     UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id             UUID REFERENCES users(id) ON DELETE SET NULL,
    conversation_id     UUID REFERENCES conversations(id) ON DELETE SET NULL,
    equipment_id        UUID REFERENCES equipment(id) ON DELETE SET NULL,
    thread_id           VARCHAR(128) NOT NULL UNIQUE, -- LangGraph checkpoint thread
    workflow_type       VARCHAR(64) NOT NULL,         -- copilot_qa, full_investigation
    status              VARCHAR(32) NOT NULL
                        CHECK (status IN ('running', 'awaiting_approval', 'completed', 'rejected', 'needs_clarification', 'failed')),
    prompt_version      VARCHAR(64),
    model_provider      VARCHAR(50),
    model_name          VARCHAR(100),
    fallback_used       BOOLEAN NOT NULL DEFAULT FALSE,
    input_tokens        INT NOT NULL DEFAULT 0,
    output_tokens       INT NOT NULL DEFAULT 0,
    estimated_cost_usd  NUMERIC(12, 6) NOT NULL DEFAULT 0,
    latency_ms          INT,
    node_trace          JSONB NOT NULL DEFAULT '[]'::jsonb, -- Sanitized node timings & tool names (no raw secrets/docs)
    error_message       TEXT,
    started_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at        TIMESTAMPTZ
);
CREATE INDEX idx_agent_exec_org_started ON agent_executions(organization_id, started_at DESC);

CREATE TABLE approvals (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id     UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    agent_execution_id  UUID NOT NULL REFERENCES agent_executions(id) ON DELETE CASCADE,
    action_type         VARCHAR(64) NOT NULL, -- create_work_order, create_incident_and_wo
    proposed_payload    JSONB NOT NULL,
    final_payload       JSONB,
    status              VARCHAR(20) NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'approved', 'approved_with_edits', 'rejected', 'expired')),
    decided_by          UUID REFERENCES users(id) ON DELETE SET NULL,
    decision_note       TEXT,
    decided_at          TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_approvals_org_status ON approvals(organization_id, status, created_at DESC);

CREATE TABLE notifications (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type            VARCHAR(64) NOT NULL, -- wo_assigned, approval_needed, ingestion_failed, critical_incident
    title           VARCHAR(200) NOT NULL,
    body            TEXT NOT NULL,
    link_path       VARCHAR(300),
    is_read         BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_notifications_user_unread ON notifications(user_id, is_read, created_at DESC);

CREATE TABLE audit_logs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID REFERENCES organizations(id) ON DELETE SET NULL,
    actor_user_id   UUID REFERENCES users(id) ON DELETE SET NULL,
    action          VARCHAR(100) NOT NULL, -- e.g. document.deleted, approval.approved, role.updated
    entity_type     VARCHAR(64) NOT NULL,
    entity_id       UUID,
    request_id      VARCHAR(64),
    metadata        JSONB NOT NULL DEFAULT '{}'::jsonb, -- Sanitized diff/context (never secrets)
    ip_address      INET,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_audit_logs_org_time ON audit_logs(organization_id, created_at DESC);
```

### 3.8 Justification for Every JSONB Field
JSONB is used **only** where schemas are legitimately polymorphic or evolve across industrial equipment types:
- `organizations.settings` (org feature flags & configurable thresholds)
- `equipment.operating_parameters` (pump flow rate vs. motor poles vs. CNC spindle RPM)
- `roles.permissions`, `sensor_datasets.columns_schema` / `quality_report`, `analysis_results.*`, `messages.structured_payload`, `agent_executions.node_trace`, `approvals.proposed_payload`, `audit_logs.metadata`.
- All core relational filters (`organization_id`, `equipment_id`, `status`, `severity`, `priority`, `due_date`, `occurred_at`) are strictly typed SQL columns with indexes.

---

## 4. Redis Keyspace Design (Tenant-Safe)

Every cache key **must** include `org:{organization_id}` and a schema/prompt version segment:
- RAG cache: `opspilot:rag:v1:org:{org_id}:eq:{eq_id|all}:hash:{query_hash}` (TTL 5 min; invalidated on doc index/delete for `org_id`)
- Dashboard KPI cache: `opspilot:dash:v1:org:{org_id}:range:{range}` (TTL 60s)
- Rate limits: `opspilot:rl:{scope}:{actor_or_ip}:{window}`
- Never cache raw user permission lists across role changes without version busting.

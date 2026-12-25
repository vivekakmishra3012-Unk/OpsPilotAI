# OpsPilot AI — LangGraph Stateful Investigation Workflow

**Document Version:** 1.0 (Phase 0)  
**Status:** Draft for Review  
**Last Updated:** 2026-12-20

---

## 1. Design Principles

1. **Minimal, purposeful nodes:** Only split into nodes with distinct responsibilities, tools, or verification boundaries. No "agent soup."
2. **Math stays in Python:** Sensor analysis runs deterministic Pandas/NumPy/Scikit-learn code; the LLM interprets verified statistical outputs.
3. **Verify before recommending:** A dedicated `evidence_verifier` node audits diagnostic claims against retrieved citations and sensor outputs, blocking unsupported facts.
4. **Pause before side effects:** Any write operation (creating an active work order, assigning a technician, sending an external alert) halts at a durable PostgreSQL checkpoint via LangGraph `interrupt()`.
5. **Idempotency & bounds:** Hard limits on step counts and revision loops; deterministic `idempotency_key` protects against duplicate execution on retries or double-clicks.

---

## 2. Workflow Graph Diagram

```mermaid
flowchart TD
    START(["Start Investigation (org_id, user_id, query, eq_id?, dataset_id?)"]) --> SUP["1. Supervisor / Request Classifier"]
    SUP --> ROUTE{"2. Workflow Router (Conditional Edge)"}

    ROUTE -->|"Needs clarification"| CLAR["Return Clarifying Question"]
    ROUTE -->|"Docs/History only"| RET["3a. Knowledge Retrieval Node"]
    ROUTE -->|"Sensor data only"| SEN["3b. Sensor Data Analysis Node"]
    ROUTE -->|"Full investigation (default)"| PAR["Run Retrieval + Sensor Analysis (Parallel Fan-out)"]

    PAR --> RET
    PAR --> SEN
    RET --> DIAG["4. Diagnostic Node"]
    SEN --> DIAG

    DIAG --> VER["5. Evidence Verifier Node"]
    VER -->|"Unsupported claims & retries < 2"| DIAG
    VER -->|"Verified or max retries reached (flag gaps)"| REC["6. Recommendation Node (Structured Output)"]

    REC --> APP{"Proposed write action?"}
    APP -->|"Read-only answer"| PERSIST["9. Result Persistence Node"]
    APP -->|"Proposes Incident / Work Order"| HITL["7. Human Approval Node (interrupt())"]

    HITL -->|"Approved / Approved w/ Edits"| EXEC["8. Action Executor (Idempotent Tools)"]
    HITL -->|"Rejected"| PERSIST

    EXEC --> PERSIST
    CLAR --> END(["End / Await User"])
    PERSIST --> END
```

---

## 3. Typed State Definition (`InvestigationState`)

```python
class InvestigationState(TypedDict):
    # Immutable tenant & trace context (injected by backend, NEVER editable by LLM)
    organization_id: str
    user_id: str
    user_role: str
    thread_id: str
    investigation_id: str
    request_id: str

    # Inputs
    user_query: str
    equipment_id: str | None
    sensor_dataset_id: str | None
    incident_id: str | None

    # Routing & control
    intent: Literal["qa_manual", "sensor_analysis", "full_investigation", "incident_report", "clarify"]
    route_plan: list[str]
    step_count: int                    # Hard cap: MAX_STEPS = 12
    verification_attempts: int         # Hard cap: MAX_VERIFY_RETRIES = 2

    # Gathered evidence (typed Pydantic dicts)
    equipment_context: dict | None
    retrieved_chunks: list[dict]       # With citation_id, scores, metadata
    sensor_analysis: dict | None       # Deterministic stats, anomalies, quality warnings
    historical_incidents: list[dict]

    # Synthesis & audit
    diagnostic_result: dict | None     # Hypotheses, evidence links, missing info
    verification_report: dict | None   # Supported claims, flagged/unsupported claims, contradictions
    recommendation: dict | None        # Summary, severity, steps, manual refs, confidence basis
    proposed_actions: list[dict]       # Structured draft actions awaiting approval

    # Human-in-the-loop
    approval_id: str | None
    approval_decision: Literal["approved", "approved_with_edits", "rejected"] | None
    approval_edits: dict | None
    approval_actor_id: str | None
    approval_note: str | None

    # Execution & errors
    executed_actions: list[dict]       # Action results + idempotency keys
    errors: list[dict]                 # Non-fatal node errors/fallbacks
    final_status: Literal["completed", "needs_clarification", "awaiting_approval", "rejected", "failed"]
```

---

## 4. Node Responsibilities & Guardrails

| Node | Uses LLM? | Read/Write Tools | Timeout / Cap | Failure Behavior |
| :--- | :--- | :--- | :--- | :--- |
| **1. `supervisor`** | Yes (Flash, structured output) | `get_equipment_details` (RO) | 15s, 2 retries | Falls back to safe `full_investigation` if equipment/dataset present, else `clarify` |
| **2. `retrieval`** | Optional rewrite | `search_knowledge_base`, `get_historical_incidents` (RO) | 20s, 2 retries | If Qdrant down → BM25 fallback with warning flag in `errors` |
| **3. `sensor_analysis`** | **No** (Pure Python) | `get_sensor_readings`, `analyze_sensor_data` (RO) | 30s | Returns structured data-quality error; diagnostic notes missing sensor evidence |
| **4. `diagnostic`** | Yes (structured output) | None (operates on state) | 30s, 2 retries | Retries with schema repair hint; fails cleanly if invalid JSON after retries |
| **5. `evidence_verifier`** | Yes + deterministic citation-ID check | None | 20s | Strips non-existent citation IDs deterministically; loops back to `diagnostic` up to 2× if unsupported claims found |
| **6. `recommendation`** | Yes (structured output) | None | 25s | Downgrades confidence to `low` if verification flagged unresolved gaps |
| **7. `human_approval`** | **No** | Writes pending `approvals` row | Durable pause (`interrupt()`) | Remains in `awaiting_approval` until authorized human decides |
| **8. `action_executor`** | **No** | `create_incident`, `create_work_order`, `assign_technician`, `send_notification` (Write) | 20s/action | Checks `idempotency_key`; records partial failure without duplicating prior successes |
| **9. `persist_result`** | **No** | Writes `agent_executions`, updates incident/message state | 10s | Transactionally saves final trace and status |

---

## 5. Authorization & Human-in-the-Loop Guarantees

1. **Non-bypassable approval check:** On resume (`POST /api/v1/approvals/{id}/decision`), FastAPI independently validates:
   - Authenticated user belongs to `approval.organization_id`.
   - User role is in `{org_admin, maintenance_engineer, plant_manager}` (`maintenance_technician` cannot approve AI-generated work orders).
   - Approval status is still `pending` (prevents double-resume race conditions via `SELECT ... FOR UPDATE`).
2. **Idempotent Execution Key:**
   - Every proposed write action carries `idempotency_key = sha256(f"{thread_id}:{approval_id}:{action_index}:{action_type}")`.
   - Target tables (`incidents`, `work_orders`) enforce a unique constraint/index on `(organization_id, idempotency_key)` when non-null.
3. **Resuming Without Repeating:**
   - Because `action_executor` records each completed action in both `executed_actions` state and the DB table with its `idempotency_key`, if action #2 fails transiently and is retried, action #1 is detected as already executed and skipped cleanly.
4. **No Autonomous Physical Control:**
   - The tool registry explicitly contains *zero* machine-control or PLC write tools. Only advisory & workflow coordination tools exist.

---

## 6. Checkpointing & Persistence Strategy

- **Production & Integration Tests:** `AsyncPostgresSaver` storing LangGraph checkpoints in a dedicated PostgreSQL schema (`langgraph_checkpoints` or LangGraph-managed tables in the same Postgres database).
- **Thread Scoping:** Backend always derives/verifies `thread_id` ownership via an `agent_executions` metadata mapping table containing `(thread_id, organization_id, user_id)` so one tenant cannot inspect or resume another tenant's thread ID even if guessed.
- **State Retention Policy:** Documented cleanup job archives closed workflow checkpoints older than 90 days while retaining summary `agent_executions` and `audit_logs` records.

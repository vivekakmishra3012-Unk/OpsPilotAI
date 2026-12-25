# OpsPilot AI — REST API Specification (v1)

**Document Version:** 1.0 (Phase 0)  
**Base Path:** `/api/v1`  
**Content Type:** `application/json` (except uploads: `multipart/form-data`, streaming: `text/event-stream`, exports: `text/csv` / `application/pdf`)

---

## 1. Conventions

- **Authentication:** `Authorization: Bearer <access_token>` (15-min JWT) + refresh token in `HttpOnly; SameSite=Lax; Secure` cookie.
- **Active Organization:** Passed via `X-Organization-Id: <uuid>` header (or embedded `org_id` claim validated against active `organization_members` in Postgres). Server rejects mismatched/inactive orgs with `403`.
- **Pagination:** `?page=1&page_size=20` (`page_size` capped at `100`). Standard envelope:
  ```json
  { "items": [], "total": 42, "page": 1, "page_size": 20, "total_pages": 3 }
  ```
- **Error Envelope (no stack traces leaked):**
  ```json
  { "error": { "code": "EQUIPMENT_NOT_FOUND", "message": "Equipment record was not found.", "request_id": "req_01j...", "details": null } }
  ```
- **Idempotency:** Write endpoints vulnerable to duplicate clicks (`POST /approvals/{id}/decision`, `POST /work-orders`, `POST /investigations`) accept `Idempotency-Key: <string>`.
- **Role Legend:** `ADM` = `org_admin`, `ENG` = `maintenance_engineer`, `TECH` = `maintenance_technician`, `MGR` = `plant_manager`, `ALL` = any authenticated org member.

---

## 2. Endpoints by Module

### 2.1 System & Health
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Liveness & dependency checks (Postgres, Qdrant, Redis) |
| `GET` | `/health/ready` | Public | Readiness probe for container orchestrators |

### 2.2 Auth & User Profile (`/auth`, `/users`)
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/auth/register` | Public | Register user account (optional initial org name) |
| `POST` | `/auth/login` | Public | Authenticate, issue access JWT + HttpOnly refresh cookie |
| `POST` | `/auth/refresh` | Cookie | Rotate refresh session and issue new access JWT |
| `POST` | `/auth/logout` | Auth | Revoke refresh session & clear cookie |
| `POST` | `/auth/password-reset/request` | Public | Request single-use reset token (generic 200 to prevent enumeration) |
| `POST` | `/auth/password-reset/confirm` | Public | Reset password & revoke active sessions |
| `GET` | `/users/me` | Auth | Profile + list of org memberships & roles |
| `PATCH` | `/users/me` | Auth | Update full name or change password |

### 2.3 Organizations & Members (`/organizations`)
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/organizations` | Auth | Create new organization (creator becomes `org_admin`) |
| `GET` | `/organizations/current` | ALL | Get current org metadata & settings |
| `PATCH` | `/organizations/current` | ADM | Update name, timezone, settings |
| `GET` | `/organizations/current/members` | ALL | List active members & roles |
| `POST` | `/organizations/current/invitations` | ADM | Send org invitation with assigned role |
| `POST` | `/organizations/invitations/accept` | Auth | Accept invitation token |
| `PATCH` | `/organizations/current/members/{member_id}` | ADM | Update member role / active status (guards last admin) |
| `GET` | `/organizations/current/audit-logs` | ADM, MGR | Paginated audit trail with filters |

### 2.4 Dashboard (`/dashboard`)
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/dashboard/summary` | ALL | Live KPI aggregates (equipment health, incidents, WOs) |
| `GET` | `/dashboard/trends?range=30d` | ALL | Downtime & equipment health trend series |
| `GET` | `/dashboard/activity` | ALL | Recent alerts, incidents & WO transitions |

### 2.5 Equipment (`/equipment`)
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/equipment` | ALL | List equipment (filter: `status`, `category`, `q`, paginated) |
| `POST` | `/equipment` | ADM, ENG | Register new equipment |
| `GET` | `/equipment/{equipment_id}` | ALL | Equipment 360° profile + summary counts |
| `PATCH` | `/equipment/{equipment_id}` | ADM, ENG | Edit equipment details / operating parameters |
| `DELETE` | `/equipment/{equipment_id}` | ADM, ENG | Soft-archive equipment (preserves history) |
| `GET` | `/equipment/{equipment_id}/sensors` | ALL | List configured sensor channels & thresholds |
| `POST` | `/equipment/{equipment_id}/sensors` | ADM, ENG | Add sensor channel definition |
| `DELETE` | `/equipment/{equipment_id}/sensors/{sensor_id}` | ADM, ENG | Remove sensor channel definition |

### 2.6 Knowledge Base & Documents (`/documents`)
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/documents` | ALL | List documents (filter: `equipment_id`, `category`, `status`, `q`) |
| `POST` | `/documents` | ADM, ENG | Multipart upload (PDF/TXT/CSV/XLSX/DOCX, max 25 MB); triggers async ingestion |
| `GET` | `/documents/{document_id}` | ALL | Document metadata, version history & ingestion status |
| `POST` | `/documents/{document_id}/versions` | ADM, ENG | Upload new version of existing document |
| `POST` | `/documents/{document_id}/retry` | ADM, ENG | Retry failed ingestion job |
| `GET` | `/documents/{document_id}/download` | ALL | Authorized file stream / short-lived signed URL |
| `DELETE` | `/documents/{document_id}` | ADM, ENG | Delete document, Qdrant vectors & stored object |
| `POST` | `/documents/search` | ALL | Direct hybrid KB search (returns ranked chunks + citations) |

### 2.7 AI Copilot & Conversations (`/conversations`)
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/conversations` | ALL | List user's org-scoped conversations |
| `POST` | `/conversations` | ALL | Create conversation (optional `equipment_id`, `title`) |
| `GET` | `/conversations/{id}` | Owner/ADM | Fetch conversation & message history |
| `PATCH` | `/conversations/{id}` | Owner | Rename conversation |
| `DELETE` | `/conversations/{id}` | Owner/ADM | Delete conversation |
| `POST` | `/conversations/{id}/messages` | ALL | Send message; returns **SSE stream** (`status`, `token`, `citation`, `done`, `error`) |

### 2.8 Investigations & Human Approvals (`/investigations`, `/approvals`)
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/investigations` | ADM, ENG, MGR | Start stateful LangGraph investigation (`equipment_id`, `sensor_dataset_id?`, `query`) |
| `GET` | `/investigations` | ALL | List investigation runs & statuses |
| `GET` | `/investigations/{id}` | ALL | Fetch execution trace, evidence, recommendation & approval status |
| `GET` | `/approvals?status=pending` | ADM, ENG, MGR | List pending/historical HITL approvals |
| `GET` | `/approvals/{id}` | ADM, ENG, MGR | Approval details + proposed payload & evidence |
| `POST` | `/approvals/{id}/decision` | ADM, ENG, MGR | Submit `approved`, `approved_with_edits`, or `rejected` → resumes LangGraph |

### 2.9 Sensor Datasets & Analytics (`/sensors`)
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/sensors/datasets` | ALL | List uploaded datasets (filter: `equipment_id`, `status`) |
| `POST` | `/sensors/datasets` | ADM, ENG | Upload CSV sensor file; triggers validation + analysis |
| `GET` | `/sensors/datasets/{id}` | ALL | Metadata, detected schema & data quality report |
| `POST` | `/sensors/datasets/{id}/analyze` | ADM, ENG | Run selected methods (`zscore`, `iqr`, `isolation_forest`) |
| `GET` | `/sensors/datasets/{id}/results` | ALL | Latest structured `analysis_results` |
| `GET` | `/sensors/datasets/{id}/series?sensor=...&max_points=1000` | ALL | Downsampled time-series with anomaly markers |
| `DELETE` | `/sensors/datasets/{id}` | ADM, ENG | Delete dataset & stored CSV |

### 2.10 Incidents (`/incidents`)
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/incidents` | ALL | List incidents (filter: `status`, `severity`, `equipment_id`, `q`) |
| `POST` | `/incidents` | ADM, ENG, MGR | Create incident |
| `GET` | `/incidents/{id}` | ALL | Incident detail + linked evidence + work orders |
| `PATCH` | `/incidents/{id}` | ADM, ENG, MGR | Update fields or transition lifecycle status (validated state machine) |
| `POST` | `/incidents/{id}/evidence` | ADM, ENG | Attach doc chunk, sensor analysis, or note |
| `GET` | `/incidents/{id}/report?format=pdf|csv` | ALL | Download structured incident report |

### 2.11 Work Orders (`/work-orders`)
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/work-orders` | ALL | List WOs (TECH defaults to assigned-to-me) |
| `POST` | `/work-orders` | ADM, ENG, MGR | Create manual work order |
| `GET` | `/work-orders/{id}` | ALL (TECH if assigned) | Work order detail & assignment info |
| `PATCH` | `/work-orders/{id}` | ADM, ENG, MGR, TECH* | Update WO (*TECH only updates status/progress/root cause on assigned WOs) |
| `POST` | `/work-orders/{id}/assign` | ADM, ENG, MGR | Assign technician within same org |
| `POST` | `/work-orders/{id}/repair-report` | ADM, ENG, TECH* | Upload repair documentation |

### 2.12 BI Analytics, Notifications & AI Evaluation
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/analytics/overview?range=30d` | ADM, ENG, MGR | Downtime, incident freq/severity, WO completion, repeat failures, tech workload |
| `GET` | `/analytics/export?type=incidents&format=csv|pdf` | ADM, MGR, ENG | Export live operational report |
| `GET` | `/notifications` | Auth | Current user's notifications |
| `POST` | `/notifications/{id}/read` | Auth | Mark notification read |
| `GET` | `/evaluations/summary` | ADM, ENG, MGR | Token usage, cost, latency, prompt versions, fallback/error rates |
| `GET` | `/evaluations/runs` | ADM, ENG | List RAG & agent evaluation benchmark runs |
| `POST` | `/evaluations/runs` | ADM | Trigger background eval job (Phase 7) |

---

## 3. SSE Streaming Contract (`/conversations/{id}/messages`)

Events sent as standard Server-Sent Events:
```text
event: status
data: {"step": "retrieving_evidence", "message": "Searching manuals and incident history..."}

event: citation
data: {"citation_id": "CIT-1", "document_name": "Motor_M102_Manual.pdf", "page_number": 12, "excerpt": "..."}

event: token
data: {"delta": "Based on the uploaded manual "}

event: done
data: {"message_id": "uuid", "structured_payload": {...}, "evidence_sufficiency": "sufficient"}

event: error
data: {"code": "LLM_TIMEOUT", "message": "The AI provider timed out. Your message was saved; please retry."}
```

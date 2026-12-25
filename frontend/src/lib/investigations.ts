import { getStoredAuth } from "@/lib/equipment";

export interface NodeTraceEntry {
  node: string;
  duration_ms: number;
  detail: string;
  status: string;
}

export interface InvestigationItem {
  id: string;
  organization_id: string;
  equipment_id: string | null;
  thread_id: string;
  workflow_type: string;
  status: string;
  user_query: string;
  prompt_version: string | null;
  model_provider: string | null;
  model_name: string | null;
  fallback_used: boolean;
  latency_ms: number | null;
  node_trace: NodeTraceEntry[];
  result_snapshot: {
    recommendation?: {
      incident_summary?: string;
      severity?: string;
      confidence?: string;
      confidence_basis?: string;
      potential_causes?: string[];
      recommended_steps?: string[];
      missing_information?: string[];
    };
    proposed_actions?: Array<Record<string, unknown>>;
    executed_actions?: Array<Record<string, unknown>>;
  } | null;
  pending_approval_id: string | null;
  error_message: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface ApprovalItem {
  id: string;
  organization_id: string;
  agent_execution_id: string;
  action_type: string;
  proposed_payload: {
    title?: string;
    description?: string;
    priority?: string;
    idempotency_key?: string;
    equipment_id?: string | null;
  };
  final_payload: Record<string, unknown> | null;
  status: string;
  decided_by: string | null;
  decision_note: string | null;
  decided_at: string | null;
  created_at: string;
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

async function reqJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { token, orgId } = getStoredAuth();
  if (!token || !orgId) throw new Error("AUTH_REQUIRED");
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  headers.set("X-Organization-Id", orgId);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${API_BASE_URL}${path}`, { ...init, headers, cache: "no-store" });
  if (res.status === 401) throw new Error("AUTH_REQUIRED");
  if (!res.ok) {
    let msg = `Request failed (HTTP ${res.status})`;
    try {
      const b = (await res.json()) as { detail?: string };
      if (typeof b.detail === "string") msg = b.detail;
    } catch {
      // default
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

export function fetchInvestigations(): Promise<InvestigationItem[]> {
  return reqJson<InvestigationItem[]>("/api/v1/investigations");
}

export function startInvestigation(payload: {
  query: string;
  equipment_id?: string | null;
  propose_work_order: boolean;
}): Promise<InvestigationItem> {
  return reqJson<InvestigationItem>("/api/v1/investigations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchApprovals(status?: string): Promise<ApprovalItem[]> {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return reqJson<ApprovalItem[]>(`/api/v1/approvals${qs}`);
}

export function decideApproval(
  approvalId: string,
  payload: {
    decision: "approved" | "approved_with_edits" | "rejected";
    edits?: Record<string, string>;
    note?: string;
  },
): Promise<ApprovalItem> {
  return reqJson<ApprovalItem>(`/api/v1/approvals/${approvalId}/decision`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

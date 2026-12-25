import { getStoredAuth } from "@/lib/equipment";

export interface IncidentItem {
  id: string;
  organization_id: string;
  equipment_id: string;
  incident_code: string;
  title: string;
  description: string;
  severity: "low" | "medium" | "high" | "critical";
  status: string;
  root_cause: string | null;
  corrective_action: string | null;
  downtime_minutes: number;
  data_origin: string;
  occurred_at: string;
  resolved_at: string | null;
  closed_at: string | null;
}

export interface WorkOrderItem {
  id: string;
  organization_id: string;
  equipment_id: string | null;
  incident_id: string | null;
  work_order_code: string;
  title: string;
  description: string;
  priority: "low" | "medium" | "high" | "critical";
  status: string;
  ai_generated: boolean;
  work_performed: string | null;
  actual_root_cause: string | null;
  due_date: string | null;
  completed_at: string | null;
  assignee_ids: string[];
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

export function fetchIncidents(): Promise<IncidentItem[]> {
  return reqJson<IncidentItem[]>("/api/v1/incidents");
}

export function createIncident(payload: {
  equipment_id: string;
  title: string;
  description: string;
  severity: string;
  downtime_minutes: number;
}): Promise<IncidentItem> {
  return reqJson<IncidentItem>("/api/v1/incidents", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateIncident(
  id: string,
  payload: {
    status?: string;
    root_cause?: string;
    corrective_action?: string;
    downtime_minutes?: number;
  },
): Promise<IncidentItem> {
  return reqJson<IncidentItem>(`/api/v1/incidents/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function fetchWorkOrders(): Promise<WorkOrderItem[]> {
  return reqJson<WorkOrderItem[]>("/api/v1/work-orders");
}

export function createWorkOrder(payload: {
  equipment_id?: string | null;
  title: string;
  description: string;
  priority: string;
}): Promise<WorkOrderItem> {
  return reqJson<WorkOrderItem>("/api/v1/work-orders", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateWorkOrder(
  id: string,
  payload: { status?: string; work_performed?: string; actual_root_cause?: string },
): Promise<WorkOrderItem> {
  return reqJson<WorkOrderItem>(`/api/v1/work-orders/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function assignTechnician(woId: string, assignee_id: string): Promise<WorkOrderItem> {
  return reqJson<WorkOrderItem>(`/api/v1/work-orders/${woId}/assign`, {
    method: "POST",
    body: JSON.stringify({ assignee_id }),
  });
}

export async function downloadIncidentsCsv(): Promise<void> {
  const { token, orgId } = getStoredAuth();
  if (!token || !orgId) throw new Error("AUTH_REQUIRED");
  const res = await fetch(`${API_BASE_URL}/api/v1/analytics/export`, {
    headers: { Authorization: `Bearer ${token}`, "X-Organization-Id": orgId },
  });
  if (!res.ok) throw new Error(`Export failed (HTTP ${res.status})`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "opspilot_incidents.csv";
  a.click();
  URL.revokeObjectURL(url);
}

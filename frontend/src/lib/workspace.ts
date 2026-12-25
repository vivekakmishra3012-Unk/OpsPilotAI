import { getStoredAuth } from "@/lib/equipment";

export interface StatusCount {
  status: string;
  count: number;
}

export interface CategoryCount {
  category: string;
  count: number;
}

export interface DashboardSummary {
  organization_id: string;
  organization_name: string;
  total_equipment: number;
  healthy_equipment: number;
  attention_equipment: number;
  critical_equipment: number;
  maintenance_equipment: number;
  archived_equipment: number;
  total_sensors: number;
  active_members: number;
  by_status: StatusCount[];
  by_category: CategoryCount[];
  open_incidents: number | null;
  critical_incidents: number | null;
  open_work_orders: number | null;
  completed_work_orders: number | null;
  indexed_documents: number | null;
  generated_at: string;
}

export interface AuditEntry {
  id: string;
  organization_id: string | null;
  actor_user_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  request_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface OrgMember {
  member_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role_code: string;
  role_name: string;
  is_active: boolean;
  joined_at: string;
}

export interface InvitationCreated {
  id: string;
  organization_id: string;
  email: string;
  role_code: string;
  expires_at: string;
  accepted_at: string | null;
  dev_invite_token: string | null;
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

async function authedFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { token, orgId } = getStoredAuth();
  if (!token || !orgId) throw new Error("AUTH_REQUIRED");
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  headers.set("X-Organization-Id", orgId);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (res.status === 401) throw new Error("AUTH_REQUIRED");
  if (!res.ok) {
    let msg = `Request failed (HTTP ${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (typeof body.detail === "string") msg = body.detail;
    } catch {
      // keep default
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

export function fetchDashboardSummary(): Promise<DashboardSummary> {
  return authedFetch<DashboardSummary>("/api/v1/dashboard/summary");
}

export function fetchDashboardActivity(limit = 20): Promise<AuditEntry[]> {
  return authedFetch<AuditEntry[]>(`/api/v1/dashboard/activity?limit=${limit}`);
}

export function fetchOrgMembers(): Promise<OrgMember[]> {
  return authedFetch<OrgMember[]>("/api/v1/organizations/current/members");
}

export function updateOrgMember(
  memberId: string,
  payload: { role_code?: string; is_active?: boolean },
): Promise<OrgMember> {
  return authedFetch<OrgMember>(`/api/v1/organizations/current/members/${memberId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function createOrgInvitation(payload: {
  email: string;
  role_code: string;
}): Promise<InvitationCreated> {
  return authedFetch<InvitationCreated>("/api/v1/organizations/current/invitations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchAuditLogs(limit = 50): Promise<AuditEntry[]> {
  return authedFetch<AuditEntry[]>(`/api/v1/organizations/current/audit-logs?limit=${limit}`);
}

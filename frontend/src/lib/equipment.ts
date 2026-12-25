export type EquipmentStatus = "healthy" | "attention" | "critical" | "maintenance" | "archived";

export interface EquipmentSensor {
  id: string;
  equipment_id: string;
  sensor_key: string;
  display_name: string;
  unit: string;
  warning_min: number | null;
  warning_max: number | null;
  critical_min: number | null;
  critical_max: number | null;
  created_at: string;
}

export interface EquipmentItem {
  id: string;
  organization_id: string;
  equipment_code: string;
  name: string;
  category: string;
  manufacturer: string | null;
  model: string | null;
  serial_number: string | null;
  location: string | null;
  installation_date: string | null;
  status: EquipmentStatus;
  operating_parameters: Record<string, string | number | boolean>;
  data_origin: string;
  archived_at: string | null;
  sensor_count: number;
  created_at: string;
  updated_at: string;
}

export interface EquipmentDetail extends EquipmentItem {
  sensors: EquipmentSensor[];
  document_count: number;
  incident_count: number;
  work_order_count: number;
}

export interface EquipmentListResponse {
  items: EquipmentItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  categories: string[];
}

export interface EquipmentCreatePayload {
  equipment_code: string;
  name: string;
  category: string;
  manufacturer?: string;
  model?: string;
  serial_number?: string;
  location?: string;
  installation_date?: string;
  status?: Exclude<EquipmentStatus, "archived">;
  operating_parameters?: Record<string, string | number>;
}

export interface SensorCreatePayload {
  sensor_key: string;
  display_name: string;
  unit: string;
  warning_min?: number | null;
  warning_max?: number | null;
  critical_min?: number | null;
  critical_max?: number | null;
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

export function getStoredAuth(): { token: string | null; orgId: string | null } {
  if (typeof window === "undefined") return { token: null, orgId: null };
  return {
    token: window.sessionStorage.getItem("opspilot_access_token"),
    orgId: window.sessionStorage.getItem("opspilot_org_id"),
  };
}

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { token, orgId } = getStoredAuth();
  if (!token || !orgId) {
    throw new Error("AUTH_REQUIRED");
  }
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
    let message = `Request failed (HTTP ${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string | Array<{ msg?: string }> };
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail) && body.detail[0]?.msg) message = body.detail[0].msg;
    } catch {
      // keep default
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export function fetchEquipmentList(params: {
  q?: string;
  status?: string;
  category?: string;
  includeArchived?: boolean;
  page?: number;
  pageSize?: number;
}): Promise<EquipmentListResponse> {
  const sp = new URLSearchParams();
  if (params.q?.trim()) sp.set("q", params.q.trim());
  if (params.status) sp.set("status", params.status);
  if (params.category) sp.set("category", params.category);
  if (params.includeArchived) sp.set("include_archived", "true");
  sp.set("page", String(params.page ?? 1));
  sp.set("page_size", String(params.pageSize ?? 20));
  return requestJson<EquipmentListResponse>(`/api/v1/equipment?${sp.toString()}`);
}

export function fetchEquipmentDetail(id: string): Promise<EquipmentDetail> {
  return requestJson<EquipmentDetail>(`/api/v1/equipment/${id}`);
}

export function createEquipment(payload: EquipmentCreatePayload): Promise<EquipmentDetail> {
  return requestJson<EquipmentDetail>("/api/v1/equipment", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateEquipment(
  id: string,
  payload: Partial<EquipmentCreatePayload> & { status?: EquipmentStatus },
): Promise<EquipmentDetail> {
  return requestJson<EquipmentDetail>(`/api/v1/equipment/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function archiveEquipment(id: string): Promise<{ message: string }> {
  return requestJson<{ message: string }>(`/api/v1/equipment/${id}`, {
    method: "DELETE",
  });
}

export function addEquipmentSensor(
  equipmentId: string,
  payload: SensorCreatePayload,
): Promise<EquipmentSensor> {
  return requestJson<EquipmentSensor>(`/api/v1/equipment/${equipmentId}/sensors`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteEquipmentSensor(
  equipmentId: string,
  sensorId: string,
): Promise<{ message: string }> {
  return requestJson<{ message: string }>(`/api/v1/equipment/${equipmentId}/sensors/${sensorId}`, {
    method: "DELETE",
  });
}

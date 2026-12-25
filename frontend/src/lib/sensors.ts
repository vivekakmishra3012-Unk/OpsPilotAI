import { getStoredAuth } from "@/lib/equipment";

export type AnomalyMethod = "composite" | "zscore" | "iqr" | "isolation_forest";

export interface SensorDatasetItem {
  id: string;
  organization_id: string;
  equipment_id: string;
  name: string;
  row_count: number | null;
  columns_schema: { timestamp_col?: string; sensors?: string[] };
  time_range_start: string | null;
  time_range_end: string | null;
  status: string;
  quality_report: {
    original_rows?: number;
    valid_rows?: number;
    dropped_rows?: number;
    duplicate_timestamps?: number;
    warnings?: string[];
  } | null;
  error_message: string | null;
  data_origin: string;
  latest_anomaly_count: number | null;
  created_at: string;
}

export interface AnalysisResultItem {
  id: string;
  sensor_dataset_id: string;
  equipment_id: string;
  method: string;
  summary_stats: Record<
    string,
    {
      count: number;
      min: number;
      max: number;
      mean: number;
      std: number;
      p95: number;
      trend_direction: string;
    }
  >;
  anomalies: Array<{
    row_index: number;
    timestamp: string;
    methods: string[];
    severity: string;
    reason: string;
  }>;
  anomaly_count: number;
  fault_predictions: Array<{
    category: string;
    label_source: string;
    confidence: string;
    evidence: string;
  }> | null;
  trend_observations: string[] | null;
  execution_ms: number | null;
  created_at: string;
}

export interface SensorSeriesResponse {
  dataset_id: string;
  sensor: string;
  points: Array<{ timestamp: string; value: number | null; is_anomaly: boolean }>;
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

async function reqJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { token, orgId } = getStoredAuth();
  if (!token || !orgId) throw new Error("AUTH_REQUIRED");
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  headers.set("X-Organization-Id", orgId);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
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

export function fetchSensorDatasets(): Promise<SensorDatasetItem[]> {
  return reqJson<SensorDatasetItem[]>("/api/v1/sensors/datasets");
}

export function uploadSensorDataset(formData: FormData): Promise<SensorDatasetItem> {
  return reqJson<SensorDatasetItem>("/api/v1/sensors/datasets", {
    method: "POST",
    body: formData,
  });
}

export function fetchSensorResults(datasetId: string): Promise<AnalysisResultItem[]> {
  return reqJson<AnalysisResultItem[]>(`/api/v1/sensors/datasets/${datasetId}/results`);
}

export function reanalyzeDataset(
  datasetId: string,
  method: AnomalyMethod,
): Promise<AnalysisResultItem> {
  return reqJson<AnalysisResultItem>(`/api/v1/sensors/datasets/${datasetId}/analyze`, {
    method: "POST",
    body: JSON.stringify({ method }),
  });
}

export function fetchSensorSeries(
  datasetId: string,
  sensor: string,
): Promise<SensorSeriesResponse> {
  return reqJson<SensorSeriesResponse>(
    `/api/v1/sensors/datasets/${datasetId}/series?sensor=${encodeURIComponent(sensor)}&max_points=400`,
  );
}

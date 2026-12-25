import type { HealthResponse, SystemOverviewResponse } from "@/types/system";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

export interface TimedHealthResult {
  data: HealthResponse;
  apiRoundTripMs: number;
  httpStatus: number;
  requestId: string | null;
}

export async function fetchHealth(): Promise<TimedHealthResult> {
  const start = performance.now();
  const res = await fetch(`${API_BASE_URL}/api/v1/health`, {
    method: "GET",
    cache: "no-store",
    headers: { Accept: "application/json" },
  });
  const apiRoundTripMs = Math.round((performance.now() - start) * 10) / 10;
  if (!res.ok) {
    throw new Error(`Health endpoint returned HTTP ${res.status}`);
  }
  const data = (await res.json()) as HealthResponse;
  return {
    data,
    apiRoundTripMs,
    httpStatus: res.status,
    requestId: res.headers.get("X-Request-Id") ?? data.request_id,
  };
}

export async function fetchSystemOverview(): Promise<SystemOverviewResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/system/overview`, {
    method: "GET",
    cache: "no-store",
    headers: { Accept: "application/json" },
  });
  if (!res.ok) {
    throw new Error(`System overview endpoint returned HTTP ${res.status}`);
  }
  return (await res.json()) as SystemOverviewResponse;
}

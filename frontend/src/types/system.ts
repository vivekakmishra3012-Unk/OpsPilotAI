export type DependencyStatus = "healthy" | "unreachable" | "degraded";

export interface DependencyHealth {
  name: string;
  status: DependencyStatus;
  latency_ms: number | null;
  endpoint_hint: string;
  message: string;
}

export interface HealthResponse {
  service: string;
  version: string;
  environment: string;
  status: "ok" | "degraded";
  timestamp: string;
  request_id: string | null;
  dependencies: Record<string, DependencyHealth>;
}

export interface PhaseInfo {
  phase: string;
  name: string;
  status: "completed" | "in_progress" | "planned";
  summary: string;
}

export interface SystemOverviewResponse {
  app_name: string;
  version: string;
  environment: string;
  python_version: string;
  api_prefix: string;
  active_phase: string;
  safety_mode: string;
  phases: PhaseInfo[];
}

export interface LatencySample {
  time: string;
  api_ms: number;
  postgres_ms: number | null;
  qdrant_ms: number | null;
  redis_ms: number | null;
}

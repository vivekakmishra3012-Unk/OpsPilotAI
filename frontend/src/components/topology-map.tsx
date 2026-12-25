"use client";

import { useState } from "react";
import type { DependencyStatus, HealthResponse } from "@/types/system";
import { StatusBadge } from "@/components/status-badge";

interface TopoNode {
  id: string;
  label: string;
  sublabel: string;
  x: number;
  y: number;
  role: string;
  status: DependencyStatus | "ok" | "planned" | "offline";
  endpoint?: string;
  detail: string;
}

function strokeFor(status: TopoNode["status"]): string {
  if (status === "healthy" || status === "ok") return "var(--ok)";
  if (status === "degraded") return "var(--warn)";
  if (status === "unreachable" || status === "offline") return "var(--err)";
  return "var(--border-strong)";
}

export function TopologyMap({
  health,
  apiOnline,
}: {
  health: HealthResponse | undefined;
  apiOnline: boolean;
}) {
  const [selectedId, setSelectedId] = useState<string>("api");

  const pg = health?.dependencies.postgres;
  const qdrant = health?.dependencies.qdrant;
  const redis = health?.dependencies.redis;

  const nodes: TopoNode[] = [
    {
      id: "ui",
      label: "Next.js UI",
      sublabel: "App Router · Port 3000",
      x: 110,
      y: 165,
      role: "Frontend Client",
      status: "ok",
      endpoint: "http://localhost:3000",
      detail: "Control-room workstation using TanStack Query + strict TypeScript.",
    },
    {
      id: "api",
      label: "FastAPI Core",
      sublabel: "REST / SSE · Port 8000",
      x: 340,
      y: 165,
      role: "Modular Monolith API",
      status: apiOnline ? "ok" : "offline",
      endpoint: "http://localhost:8000/api/v1",
      detail: "Request-ID middleware, structured JSON logs, RBAC guard seams, health probes.",
    },
    {
      id: "postgres",
      label: "PostgreSQL 16",
      sublabel: pg?.latency_ms != null ? `${pg.latency_ms} ms` : "Primary Store · 5432",
      x: 610,
      y: 62,
      role: "Source of Truth + Full-Text Search",
      status: apiOnline ? (pg?.status ?? "unreachable") : "unreachable",
      endpoint: pg?.endpoint_hint ?? "postgresql+asyncpg://localhost:5432",
      detail: pg?.message ?? "Backend unreachable; cannot probe PostgreSQL.",
    },
    {
      id: "qdrant",
      label: "Qdrant",
      sublabel: qdrant?.latency_ms != null ? `${qdrant.latency_ms} ms` : "Vectors · 6333",
      x: 610,
      y: 165,
      role: "Dense Vector Retrieval",
      status: apiOnline ? (qdrant?.status ?? "unreachable") : "unreachable",
      endpoint: qdrant?.endpoint_hint ?? "http://localhost:6333",
      detail: qdrant?.message ?? "Backend unreachable; cannot probe Qdrant.",
    },
    {
      id: "redis",
      label: "Redis 7",
      sublabel: redis?.latency_ms != null ? `${redis.latency_ms} ms` : "Cache · 6379",
      x: 610,
      y: 268,
      role: "Cache Service",
      status: apiOnline ? (redis?.status ?? "unreachable") : "unreachable",
      endpoint: redis?.endpoint_hint ?? "redis://localhost:6379",
      detail: redis?.message ?? "Backend unreachable; cannot probe Redis.",
    },
    {
      id: "llm",
      label: "LangGraph + LLM",
      sublabel: "Ollama / Gemini / OpenAI",
      x: 840,
      y: 115,
      role: "Stateful Investigation Engine",
      status: apiOnline ? "ok" : "offline",
      detail: "9-node investigation graph with evidence verification and HITL interrupts.",
    },
  ];

  const edges: Array<{ from: string; to: string; dashed?: boolean; status: TopoNode["status"] }> = [
    { from: "ui", to: "api", status: apiOnline ? "ok" : "offline" },
    { from: "api", to: "postgres", status: apiOnline ? (pg?.status ?? "unreachable") : "unreachable" },
    { from: "api", to: "qdrant", status: apiOnline ? (qdrant?.status ?? "unreachable") : "unreachable" },
    { from: "api", to: "redis", status: apiOnline ? (redis?.status ?? "unreachable") : "unreachable" },
    { from: "api", to: "llm", status: apiOnline ? "ok" : "offline" },
  ];

  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const selected = byId[selectedId] ?? nodes[1];

  return (
    <div className="space-y-4">
      <div className="overflow-x-auto rounded border border-[var(--border-hairline)] bg-[var(--bg-canvas)] precision-grid p-4">
        <svg viewBox="0 0 960 330" className="w-full min-w-[740px]" role="img" aria-label="Service Topology">
          {edges.map((e) => {
            const a = byId[e.from];
            const b = byId[e.to];
            return (
              <line
                key={`${e.from}-${e.to}`}
                x1={a.x + 76}
                y1={a.y}
                x2={b.x - 76}
                y2={b.y}
                stroke={strokeFor(e.status)}
                strokeWidth={e.dashed ? 1.25 : 1.75}
                strokeDasharray={e.dashed ? "5 5" : undefined}
                opacity={e.status === "planned" ? 0.45 : 0.85}
              />
            );
          })}

          {nodes.map((n) => {
            const active = n.id === selected.id;
            const ring = strokeFor(n.status);
            return (
              <g
                key={n.id}
                transform={`translate(${n.x - 76}, ${n.y - 30})`}
                onClick={() => setSelectedId(n.id)}
                className="cursor-pointer"
              >
                <rect
                  width="152"
                  height="60"
                  rx="4"
                  fill="var(--bg-surface)"
                  stroke={active ? "var(--accent)" : ring}
                  strokeWidth={active ? 2 : 1.25}
                  strokeDasharray={n.status === "planned" ? "4 3" : undefined}
                />
                <circle cx="15" cy="21" r="4" fill={ring} />
                <text
                  x="27"
                  y="24"
                  fill="var(--text-primary)"
                  fontSize="12"
                  fontWeight="600"
                  fontFamily="var(--font-sans)"
                >
                  {n.label}
                </text>
                <text
                  x="14"
                  y="44"
                  fill="var(--text-muted)"
                  fontSize="10"
                  fontFamily="var(--font-mono)"
                >
                  {n.sublabel}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      <div className="flex flex-col justify-between gap-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 sm:flex-row sm:items-center">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="text-sm font-semibold text-[var(--text-primary)]">{selected.label}</span>
            <StatusBadge status={selected.status} />
          </div>
          <p className="text-xs text-[var(--text-secondary)]">{selected.detail}</p>
          {selected.endpoint && (
            <p className="font-mono text-[11px] text-[var(--text-muted)]">
              Endpoint: <span className="text-[var(--text-secondary)]">{selected.endpoint}</span>
            </p>
          )}
        </div>
        <div className="shrink-0 font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
          Click any node to inspect
        </div>
      </div>
    </div>
  );
}

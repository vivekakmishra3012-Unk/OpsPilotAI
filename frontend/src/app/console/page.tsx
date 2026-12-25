"use client";

import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  Database,
  ExternalLink,
  Layers,
  ListChecks,
  Moon,
  Network,
  RefreshCw,
  Server,
  ShieldAlert,
  Sun,
  Terminal,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { BrandMark } from "@/components/brand-mark";
import { LatencyChart } from "@/components/latency-chart";
import { useTheme } from "@/components/providers";
import { StatusBadge } from "@/components/status-badge";
import { TopologyMap } from "@/components/topology-map";
import { API_BASE_URL, fetchHealth, fetchSystemOverview } from "@/lib/api";
import type { DependencyHealth, LatencySample } from "@/types/system";

type ConsoleTab = "health" | "topology" | "diagnostics";

const NAV_ITEMS: Array<{ id: ConsoleTab; label: string; icon: typeof Activity; code: string }> = [
  { id: "health", label: "System Health", icon: Activity, code: "SYS" },
  { id: "topology", label: "Service Topology", icon: Network, code: "MAP" },
  { id: "diagnostics", label: "Raw Diagnostics", icon: Terminal, code: "LOG" },
];

const POLL_OPTIONS = [
  { label: "Off", value: 0 },
  { label: "5s", value: 5000 },
  { label: "15s", value: 15000 },
];

export default function ConsolePage() {
  const { theme, toggleTheme } = useTheme();
  const [activeTab, setActiveTab] = useState<ConsoleTab>("health");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [pollMs, setPollMs] = useState<number>(0);
  const [samples, setSamples] = useState<LatencySample[]>([]);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const healthQuery = useQuery({
    queryKey: ["console-health"],
    queryFn: fetchHealth,
    refetchInterval: pollMs > 0 ? pollMs : false,
  });

  const overviewQuery = useQuery({
    queryKey: ["console-overview"],
    queryFn: fetchSystemOverview,
  });

  // Record only actual observed poll results into session telemetry history.
  useEffect(() => {
    if (!healthQuery.data) return;
    const { data, apiRoundTripMs } = healthQuery.data;
    const ts = new Date(data.timestamp).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    });
    const nextSample: LatencySample = {
      time: ts,
      api_ms: apiRoundTripMs,
      postgres_ms: data.dependencies.postgres?.latency_ms ?? null,
      qdrant_ms: data.dependencies.qdrant?.latency_ms ?? null,
      redis_ms: data.dependencies.redis?.latency_ms ?? null,
    };
    setSamples((prev) => {
      const last = prev[prev.length - 1];
      if (last && last.time === nextSample.time && last.api_ms === nextSample.api_ms) {
        return prev;
      }
      return [...prev.slice(-29), nextSample];
    });
  }, [healthQuery.data]);

  const copyText = useCallback((key: string, text: string) => {
    navigator.clipboard?.writeText(text).then(() => {
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 1800);
    });
  }, []);

  const health = healthQuery.data?.data;
  const deps: DependencyHealth[] = health ? Object.values(health.dependencies) : [];
  const healthyCount = deps.filter((d) => d.status === "healthy").length;
  const apiOnline = !healthQuery.isError && Boolean(health);

  const dockerCmd = "docker compose up -d";

  return (
    <div className="flex min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Left Navigation Rail */}
      <aside
        className={`flex shrink-0 flex-col border-r border-[var(--border-hairline)] bg-[var(--bg-surface)] transition-[width] duration-150 ${
          sidebarOpen ? "w-56" : "w-14"
        }`}
      >
        {/* Brand */}
        <div className="flex h-14 items-center justify-between border-b border-[var(--border-hairline)] px-3">
          <Link href="/" className="flex items-center gap-2.5 overflow-hidden">
            <BrandMark size={24} />
            {sidebarOpen && (
              <div className="truncate">
                <p className="text-xs font-semibold leading-none tracking-tight">OpsPilot AI</p>
                <p className="mt-0.5 font-mono text-[9px] uppercase tracking-wider text-[var(--text-muted)]">
                  Control Room
                </p>
              </div>
            )}
          </Link>
        </div>

        {/* Navigation Items */}
        <nav className="flex-1 space-y-1 p-2" aria-label="Console sections">
          {sidebarOpen && (
            <p className="px-2 pb-1 pt-2 font-mono text-[9px] font-medium uppercase tracking-widest text-[var(--text-muted)]">
              Runtime
            </p>
          )}
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveTab(item.id)}
                title={!sidebarOpen ? item.label : undefined}
                className={`flex w-full items-center gap-2.5 rounded px-2.5 py-2 text-left text-xs transition-colors ${
                  active
                    ? "border border-[var(--accent)]/30 bg-[var(--accent-muted)] font-medium text-[var(--accent)]"
                    : "border border-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {sidebarOpen && (
                  <>
                    <span className="flex-1 truncate">{item.label}</span>
                    <span className="font-mono text-[9px] opacity-60">{item.code}</span>
                  </>
                )}
              </button>
            );
          })}

          {sidebarOpen && (
            <div className="mt-6 border-t border-[var(--border-hairline)] pt-4">
              <p className="px-2 pb-2 font-mono text-[9px] font-medium uppercase tracking-widest text-[var(--text-muted)]">
                External Links
              </p>
              <Link
                href="/dashboard"
                className="flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <Activity className="h-3.5 w-3.5" />
                Live Dashboard
              </Link>
              <Link
                href="/equipment"
                className="mt-1 flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <Server className="h-3.5 w-3.5" />
                Equipment Registry
              </Link>
              <Link
                href="/knowledge"
                className="mt-1 flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <Database className="h-3.5 w-3.5" />
                Knowledge Base
              </Link>
              <Link
                href="/copilot"
                className="mt-1 flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <Terminal className="h-3.5 w-3.5" />
                AI Copilot
              </Link>
              <Link
                href="/sensors"
                className="mt-1 flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <Activity className="h-3.5 w-3.5" />
                Sensor Analytics
              </Link>
              <Link
                href="/investigations"
                className="mt-1 flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <Network className="h-3.5 w-3.5" />
                Investigations
              </Link>
              <Link
                href="/incidents"
                className="mt-1 flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <ShieldAlert className="h-3.5 w-3.5" />
                Incidents
              </Link>
              <Link
                href="/work-orders"
                className="mt-1 flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <Server className="h-3.5 w-3.5" />
                Work Orders
              </Link>
              <Link
                href="/evaluations"
                className="mt-1 flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <Activity className="h-3.5 w-3.5" />
                AI Evals &amp; Cost
              </Link>
              <Link
                href="/team"
                className="mt-1 flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <ListChecks className="h-3.5 w-3.5" />
                Team &amp; Audit
              </Link>
              <a
                href={`${API_BASE_URL}/docs`}
                target="_blank"
                rel="noreferrer"
                className="mt-1 flex items-center justify-between rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <span className="flex items-center gap-2">
                  <Server className="h-3.5 w-3.5" />
                  Swagger Docs
                </span>
                <ExternalLink className="h-3 w-3 opacity-60" />
              </a>
              <Link
                href="/login"
                className="mt-1 flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <ShieldAlert className="h-3.5 w-3.5" />
                Sign In / Workspace
              </Link>
              <Link
                href="/"
                className="mt-1 flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <Layers className="h-3.5 w-3.5" />
                Overview Page
              </Link>
            </div>
          )}
        </nav>

        {/* Collapse Button */}
        <div className="border-t border-[var(--border-hairline)] p-2">
          <button
            type="button"
            onClick={() => setSidebarOpen((v) => !v)}
            className="flex w-full items-center justify-center gap-1.5 rounded border border-[var(--border-hairline)] py-1.5 font-mono text-[10px] text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
          >
            {sidebarOpen ? (
              <>
                <ChevronLeft className="h-3.5 w-3.5" />
                Collapse
              </>
            ) : (
              <ChevronRight className="h-3.5 w-3.5" />
            )}
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Command Header */}
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-[var(--border-hairline)] bg-[var(--bg-surface)]/95 px-4 backdrop-blur sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <h1 className="truncate text-sm font-semibold">
              {NAV_ITEMS.find((i) => i.id === activeTab)?.label}
            </h1>
            <span className="hidden h-4 w-px bg-[var(--border-hairline)] sm:block" />
            <StatusBadge
              status={
                healthQuery.isLoading
                  ? "loading"
                  : healthQuery.isError
                    ? "offline"
                    : health?.status === "ok"
                      ? "ok"
                      : "degraded"
              }
              customLabel={
                healthQuery.isLoading
                  ? "PROBING"
                  : healthQuery.isError
                    ? "API OFFLINE"
                    : health?.status === "ok"
                      ? "ALL SYSTEMS OK"
                      : `${healthyCount}/${deps.length} DEPS OK`
              }
            />
          </div>

          <div className="flex items-center gap-2">
            {/* Auto-poll selector */}
            <div className="hidden items-center overflow-hidden rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] sm:flex">
              <span className="border-r border-[var(--border-hairline)] px-2 py-1 font-mono text-[10px] text-[var(--text-muted)]">
                POLL
              </span>
              {POLL_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setPollMs(opt.value)}
                  className={`px-2 py-1 font-mono text-[10px] transition-colors ${
                    pollMs === opt.value
                      ? "bg-[var(--accent-muted)] font-semibold text-[var(--accent)]"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => {
                healthQuery.refetch();
                overviewQuery.refetch();
              }}
              disabled={healthQuery.isFetching}
              className="inline-flex h-8 items-center gap-1.5 rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] px-2.5 text-xs font-medium text-[var(--text-primary)] transition-colors hover:border-[var(--border-strong)] disabled:opacity-60"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${healthQuery.isFetching ? "animate-spin" : ""}`}
              />
              <span className="hidden sm:inline">Refresh</span>
            </button>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="inline-flex h-8 w-8 items-center justify-center rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
          </div>
        </header>

        {/* Body */}
        <main className="flex-1 space-y-5 p-4 sm:p-6">
          {/* API Offline Banner */}
          {healthQuery.isError && (
            <div className="flex flex-col justify-between gap-3 rounded border border-[var(--err)]/40 bg-[var(--err-muted)] p-4 sm:flex-row sm:items-center">
              <div className="flex items-start gap-2.5">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[var(--err)]" />
                <div>
                  <p className="text-xs font-semibold text-[var(--err)]">
                    FastAPI backend is unreachable at {API_BASE_URL}
                  </p>
                  <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
                    Start it with <code className="font-mono">uvicorn app.main:app --reload</code>{" "}
                    inside <code className="font-mono">backend/</code>, then click Refresh.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => healthQuery.refetch()}
                className="shrink-0 rounded border border-[var(--err)]/40 bg-[var(--bg-surface)] px-3 py-1.5 font-mono text-[11px] font-medium text-[var(--err)] hover:bg-[var(--bg-elevated)]"
              >
                Retry Probe
              </button>
            </div>
          )}

          {/* TAB 1: System Health */}
          {activeTab === "health" && (
            <div className="space-y-5">
              {/* Telemetry KPI Strip (strictly live values) */}
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                  <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                    FastAPI Control Plane
                  </p>
                  <div className="mt-2 flex items-baseline justify-between">
                    <span className="font-mono text-xl font-semibold tabular-nums">
                      {apiOnline ? "ONLINE" : healthQuery.isLoading ? "…" : "OFFLINE"}
                    </span>
                    <span className="font-mono text-xs text-[var(--text-secondary)] tabular-nums">
                      {healthQuery.data ? `${healthQuery.data.apiRoundTripMs} ms` : "—"}
                    </span>
                  </div>
                </div>

                <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                  <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                    Connected Dependencies
                  </p>
                  <div className="mt-2 flex items-baseline justify-between">
                    <span className="font-mono text-xl font-semibold tabular-nums">
                      {apiOnline ? `${healthyCount} / ${deps.length}` : "—"}
                    </span>
                    <span className="font-mono text-xs text-[var(--text-muted)]">
                      PG · Qdrant · Redis
                    </span>
                  </div>
                </div>

                <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                  <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                    Runtime Environment
                  </p>
                  <div className="mt-2 flex items-baseline justify-between">
                    <span className="font-mono text-xl font-semibold uppercase">
                      {health?.environment ?? overviewQuery.data?.environment ?? "—"}
                    </span>
                    <span className="font-mono text-xs text-[var(--text-muted)] tabular-nums">
                      {overviewQuery.data ? `Py ${overviewQuery.data.python_version}` : "—"}
                    </span>
                  </div>
                </div>

                <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                  <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                    Samples Recorded
                  </p>
                  <div className="mt-2 flex items-baseline justify-between">
                    <span className="font-mono text-xl font-semibold tabular-nums">
                      {samples.length}
                    </span>
                    <span className="font-mono text-xs text-[var(--text-muted)]">
                      {pollMs > 0 ? `Auto ${pollMs / 1000}s` : "Manual"}
                    </span>
                  </div>
                </div>
              </div>

              {/* Dependency Probe Cards */}
              <section className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <h2 className="font-mono text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                    Infrastructure Probes
                  </h2>
                  {health && (
                    <span className="font-mono text-[10px] text-[var(--text-muted)] tabular-nums">
                      Last check: {new Date(health.timestamp).toLocaleTimeString()}
                    </span>
                  )}
                </div>

                <div className="grid gap-3 lg:grid-cols-3">
                  {(deps.length > 0
                    ? deps
                    : [
                        {
                          name: "PostgreSQL",
                          status: "unreachable" as const,
                          latency_ms: null,
                          endpoint_hint: "—",
                          message: "Waiting for backend probe...",
                        },
                        {
                          name: "Qdrant",
                          status: "unreachable" as const,
                          latency_ms: null,
                          endpoint_hint: "—",
                          message: "Waiting for backend probe...",
                        },
                        {
                          name: "Redis",
                          status: "unreachable" as const,
                          latency_ms: null,
                          endpoint_hint: "—",
                          message: "Waiting for backend probe...",
                        },
                      ]
                  ).map((dep) => {
                    const barPct =
                      dep.latency_ms == null ? 0 : Math.min(100, Math.round((dep.latency_ms / 1500) * 100));
                    return (
                      <div
                        key={dep.name}
                        className="flex flex-col justify-between rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4"
                      >
                        <div>
                          <div className="flex items-center justify-between">
                            <div className="flex items-center gap-2">
                              <Database className="h-4 w-4 text-[var(--text-muted)]" />
                              <span className="text-sm font-semibold">{dep.name}</span>
                            </div>
                            <StatusBadge status={healthQuery.isLoading ? "loading" : dep.status} />
                          </div>
                          <p className="mt-2 font-mono text-[11px] text-[var(--text-muted)]">
                            {dep.endpoint_hint}
                          </p>
                          <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                            {dep.message}
                          </p>
                        </div>

                        <div className="mt-4 space-y-1.5 border-t border-[var(--border-hairline)] pt-3">
                          <div className="flex items-center justify-between font-mono text-[10px]">
                            <span className="text-[var(--text-muted)]">PROBE LATENCY</span>
                            <span className="tabular-nums text-[var(--text-primary)]">
                              {dep.latency_ms != null ? `${dep.latency_ms} ms` : "—"}
                            </span>
                          </div>
                          <div className="h-1 w-full overflow-hidden rounded bg-[var(--bg-subtle)]">
                            <div
                              className="h-full transition-all"
                              style={{
                                width: `${barPct}%`,
                                backgroundColor:
                                  dep.status === "healthy"
                                    ? "var(--ok)"
                                    : dep.status === "degraded"
                                      ? "var(--warn)"
                                      : "var(--err)",
                              }}
                            />
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>

              {/* Live Latency Chart + Quick Bring-up */}
              <div className="grid gap-4 xl:grid-cols-3">
                <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 xl:col-span-2">
                  <div className="mb-3 flex items-center justify-between">
                    <div>
                      <h2 className="text-sm font-semibold">Live Probe Latency History</h2>
                      <p className="text-xs text-[var(--text-muted)]">
                        Actual measurements recorded during this browser session (max 30 samples).
                      </p>
                    </div>
                    {samples.length > 0 && (
                      <button
                        type="button"
                        onClick={() => setSamples([])}
                        className="rounded border border-[var(--border-hairline)] px-2 py-1 font-mono text-[10px] text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                      >
                        Clear
                      </button>
                    )}
                  </div>
                  <LatencyChart samples={samples} />
                </section>

                <section className="flex flex-col justify-between rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                  <div className="space-y-3">
                    <h2 className="text-sm font-semibold">Bring Up Infrastructure</h2>
                    <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                      If PostgreSQL, Qdrant, or Redis show unreachable, start the local Docker
                      Compose stack from the repo root—or point <code className="font-mono">.env</code>{" "}
                      to Neon, Qdrant Cloud, and Redis.
                    </p>
                    <div className="flex items-center justify-between rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 py-2">
                      <code className="font-mono text-xs text-[var(--accent)]">{dockerCmd}</code>
                      <button
                        type="button"
                        onClick={() => copyText("docker", dockerCmd)}
                        aria-label="Copy docker command"
                        className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                      >
                        {copiedKey === "docker" ? (
                          <Check className="h-3.5 w-3.5 text-[var(--ok)]" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                      </button>
                    </div>
                  </div>
                  <div className="mt-4 rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] p-3 font-mono text-[10px] leading-relaxed text-[var(--text-muted)]">
                    SAFETY: OpsPilot AI is strictly advisory. No autonomous PLC or machine-control
                    commands exist in this platform.
                  </div>
                </section>
              </div>
            </div>
          )}

          {/* TAB 2: Service Topology */}
          {activeTab === "topology" && (
            <section className="space-y-3">
              <div>
                <h2 className="text-sm font-semibold">Live Runtime Service Topology</h2>
                <p className="text-xs text-[var(--text-muted)]">
                  Node borders and link colors reflect real probe status from{" "}
                  <code className="font-mono">/api/v1/health</code>. Click a node
                  for details.
                </p>
              </div>
              <TopologyMap health={health} apiOnline={apiOnline} />
            </section>
          )}

          {/* TAB 4: Raw Diagnostics */}
          {activeTab === "diagnostics" && (
            <section className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold">Raw Health Payload Inspector</h2>
                  <p className="font-mono text-[11px] text-[var(--text-muted)]">
                    Request ID: {healthQuery.data?.requestId ?? "—"} · HTTP{" "}
                    {healthQuery.data?.httpStatus ?? "—"}
                  </p>
                </div>
                {health && (
                  <button
                    type="button"
                    onClick={() => copyText("json", JSON.stringify(health, null, 2))}
                    className="inline-flex items-center gap-1.5 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-1.5 font-mono text-[11px] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                  >
                    {copiedKey === "json" ? (
                      <>
                        <Check className="h-3.5 w-3.5 text-[var(--ok)]" />
                        Copied
                      </>
                    ) : (
                      <>
                        <Copy className="h-3.5 w-3.5" />
                        Copy JSON
                      </>
                    )}
                  </button>
                )}
              </div>

              <pre className="max-h-[460px] overflow-auto rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 font-mono text-xs leading-relaxed text-[var(--text-secondary)]">
                {health
                  ? JSON.stringify(health, null, 2)
                  : healthQuery.isError
                    ? `ERROR: ${healthQuery.error instanceof Error ? healthQuery.error.message : "Failed to reach backend"}`
                    : "Probing backend..."}
              </pre>
            </section>
          )}
        </main>
      </div>
    </div>
  );
}

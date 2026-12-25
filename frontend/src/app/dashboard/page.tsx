"use client";

import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowRight,
  Cpu,
  LayoutDashboard,
  RefreshCw,
} from "lucide-react";
import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { WorkspaceShell } from "@/components/workspace-shell";
import { fetchDashboardActivity, fetchDashboardSummary } from "@/lib/workspace";

const STATUS_COLORS: Record<string, string> = {
  healthy: "var(--ok)",
  attention: "var(--warn)",
  critical: "var(--err)",
  maintenance: "var(--accent)",
};

export default function DashboardPage() {
  const summaryQuery = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: fetchDashboardSummary,
    retry: false,
  });

  const activityQuery = useQuery({
    queryKey: ["dashboard-activity"],
    queryFn: () => fetchDashboardActivity(15),
    retry: false,
  });

  const isAuthRequired =
    summaryQuery.isError &&
    summaryQuery.error instanceof Error &&
    summaryQuery.error.message === "AUTH_REQUIRED";

  const summary = summaryQuery.data;

  return (
    <WorkspaceShell
      title="Operations Dashboard"
      subtitle={
        summary
          ? `${summary.organization_name} · Live PostgreSQL aggregates`
          : "Fleet health, asset distribution, and operational activity"
      }
      actions={
        <button
          type="button"
          onClick={() => {
            summaryQuery.refetch();
            activityQuery.refetch();
          }}
          disabled={summaryQuery.isFetching}
          className="inline-flex h-8 items-center gap-1.5 rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] px-2.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--border-strong)] disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${summaryQuery.isFetching ? "animate-spin" : ""}`} />
          Refresh
        </button>
      }
    >
      {isAuthRequired ? (
        <div className="flex flex-col items-center justify-center rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-16 text-center">
          <LayoutDashboard className="h-8 w-8 text-[var(--text-muted)]" />
          <h2 className="mt-3 text-sm font-semibold">Sign in to view live plant metrics</h2>
          <p className="mt-1 max-w-md text-xs text-[var(--text-secondary)]">
            Every KPI and chart on this dashboard queries real organization records from PostgreSQL.
            No hardcoded demo numbers are displayed.
          </p>
          <div className="mt-5 flex items-center gap-2.5">
            <Link
              href="/login"
              className="inline-flex h-9 items-center rounded bg-[var(--text-primary)] px-4 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90"
            >
              Sign In
            </Link>
            <Link
              href="/console"
              className="inline-flex h-9 items-center rounded border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-4 text-xs font-medium hover:bg-[var(--bg-subtle)]"
            >
              Inspect System Health
            </Link>
          </div>
        </div>
      ) : summaryQuery.isError ? (
        <div className="flex items-start gap-2.5 rounded border border-[var(--err)]/40 bg-[var(--err-muted)] p-4 text-xs text-[var(--err)]">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="font-semibold">Unable to load dashboard summary</p>
            <p className="mt-0.5 text-[var(--text-secondary)]">
              {summaryQuery.error instanceof Error ? summaryQuery.error.message : "Unknown error."}
            </p>
          </div>
        </div>
      ) : summaryQuery.isLoading ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <div
              key={i}
              className="h-24 animate-pulse rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]"
            />
          ))}
        </div>
      ) : summary ? (
        <div className="space-y-5">
          {/* Primary Live KPI Strip */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
              <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                Active Equipment
              </p>
              <div className="mt-2 flex items-baseline justify-between">
                <span className="font-mono text-2xl font-semibold tabular-nums">
                  {summary.total_equipment}
                </span>
                <span className="font-mono text-[10px] text-[var(--text-muted)] tabular-nums">
                  {summary.archived_equipment} archived
                </span>
              </div>
            </div>

            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
              <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                Healthy Assets
              </p>
              <div className="mt-2 flex items-baseline justify-between">
                <span className="font-mono text-2xl font-semibold tabular-nums text-[var(--ok)]">
                  {summary.healthy_equipment}
                </span>
                <span className="font-mono text-[10px] text-[var(--text-muted)] tabular-nums">
                  {summary.total_equipment > 0
                    ? `${Math.round((summary.healthy_equipment / summary.total_equipment) * 100)}% fleet`
                    : "0%"}
                </span>
              </div>
            </div>

            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
              <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                Attention / Critical
              </p>
              <div className="mt-2 flex items-baseline justify-between">
                <span
                  className="font-mono text-2xl font-semibold tabular-nums"
                  style={{
                    color:
                      summary.critical_equipment > 0
                        ? "var(--err)"
                        : summary.attention_equipment > 0
                          ? "var(--warn)"
                          : "var(--text-primary)",
                  }}
                >
                  {summary.attention_equipment + summary.critical_equipment}
                </span>
                <span className="font-mono text-[10px] text-[var(--text-muted)] tabular-nums">
                  {summary.critical_equipment} critical
                </span>
              </div>
            </div>

            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
              <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                Sensors / Team
              </p>
              <div className="mt-2 flex items-baseline justify-between">
                <span className="font-mono text-2xl font-semibold tabular-nums">
                  {summary.total_sensors}
                </span>
                <span className="font-mono text-[10px] text-[var(--text-muted)] tabular-nums">
                  {summary.active_members} member{summary.active_members === 1 ? "" : "s"}
                </span>
              </div>
            </div>
          </div>

          {/* Live Operational Counters (SQL aggregates across Docs, Incidents & WOs) */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { label: "Indexed Manuals", value: summary.indexed_documents, href: "/knowledge" },
              { label: "Critical Incidents", value: summary.critical_incidents, href: "/incidents" },
              { label: "Open Work Orders", value: summary.open_work_orders, href: "/work-orders" },
              { label: "Completed Work Orders", value: summary.completed_work_orders, href: "/work-orders" },
            ].map((item) => (
              <Link
                key={item.label}
                href={item.href}
                className="flex items-center justify-between rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-4 py-3 transition-colors hover:border-[var(--accent)]/40 hover:bg-[var(--bg-elevated)]"
              >
                <div>
                  <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                    {item.label}
                  </p>
                  <p className="mt-0.5 font-mono text-lg font-semibold tabular-nums text-[var(--text-primary)]">
                    {item.value ?? 0}
                  </p>
                </div>
                <span className="rounded border border-[var(--ok)]/30 bg-[var(--ok-muted)] px-1.5 py-0.5 font-mono text-[9px] text-[var(--ok)]">
                  LIVE
                </span>
              </Link>
            ))}
          </div>

          {/* Charts */}
          <div className="grid gap-4 xl:grid-cols-2">
            <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
              <h2 className="text-sm font-semibold">Asset Health Distribution</h2>
              <p className="mb-3 text-xs text-[var(--text-muted)]">
                Live SQL count grouped by equipment operating status.
              </p>
              {summary.total_equipment === 0 ? (
                <div className="flex h-[220px] flex-col items-center justify-center rounded border border-dashed border-[var(--border-strong)] text-center">
                  <Cpu className="h-6 w-6 text-[var(--text-muted)]" />
                  <p className="mt-2 text-xs text-[var(--text-secondary)]">No equipment registered yet</p>
                  <Link
                    href="/equipment"
                    className="mt-3 inline-flex items-center gap-1 font-mono text-[11px] text-[var(--accent)] hover:underline"
                  >
                    Register first asset <ArrowRight className="h-3 w-3" />
                  </Link>
                </div>
              ) : (
                <div className="h-[220px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={summary.by_status} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
                      <CartesianGrid stroke="var(--border-hairline)" strokeDasharray="3 3" vertical={false} />
                      <XAxis
                        dataKey="status"
                        stroke="var(--text-muted)"
                        tick={{ fill: "var(--text-muted)", fontSize: 10, fontFamily: "var(--font-mono)" }}
                        tickLine={false}
                      />
                      <YAxis
                        allowDecimals={false}
                        stroke="var(--text-muted)"
                        tick={{ fill: "var(--text-muted)", fontSize: 10, fontFamily: "var(--font-mono)" }}
                        tickLine={false}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "var(--bg-elevated)",
                          borderColor: "var(--border-strong)",
                          borderRadius: "4px",
                          fontSize: "11px",
                          fontFamily: "var(--font-mono)",
                        }}
                      />
                      <Bar dataKey="count" radius={[3, 3, 0, 0]} isAnimationActive={false}>
                        {summary.by_status.map((entry) => (
                          <Cell
                            key={entry.status}
                            fill={STATUS_COLORS[entry.status] ?? "var(--accent)"}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>

            <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
              <h2 className="text-sm font-semibold">Fleet Breakdown by Category</h2>
              <p className="mb-3 text-xs text-[var(--text-muted)]">
                Active machines grouped by registered equipment category.
              </p>
              {summary.by_category.length === 0 ? (
                <div className="flex h-[220px] items-center justify-center rounded border border-dashed border-[var(--border-strong)] font-mono text-xs text-[var(--text-muted)]">
                  No category data yet
                </div>
              ) : (
                <div className="h-[220px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={summary.by_category} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
                      <CartesianGrid stroke="var(--border-hairline)" strokeDasharray="3 3" vertical={false} />
                      <XAxis
                        dataKey="category"
                        stroke="var(--text-muted)"
                        tick={{ fill: "var(--text-muted)", fontSize: 10, fontFamily: "var(--font-mono)" }}
                        tickLine={false}
                      />
                      <YAxis
                        allowDecimals={false}
                        stroke="var(--text-muted)"
                        tick={{ fill: "var(--text-muted)", fontSize: 10, fontFamily: "var(--font-mono)" }}
                        tickLine={false}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "var(--bg-elevated)",
                          borderColor: "var(--border-strong)",
                          borderRadius: "4px",
                          fontSize: "11px",
                          fontFamily: "var(--font-mono)",
                        }}
                      />
                      <Bar dataKey="count" fill="var(--accent)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>
          </div>

          {/* Live Audit Activity Stream */}
          <section className="overflow-hidden rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
            <div className="flex items-center justify-between border-b border-[var(--border-hairline)] px-4 py-3">
              <div>
                <h2 className="text-sm font-semibold">Recent Activity &amp; Audit Events</h2>
                <p className="text-xs text-[var(--text-muted)]">
                  Immutable actions recorded for {summary.organization_name}.
                </p>
              </div>
              <Link href="/team" className="font-mono text-[11px] text-[var(--accent)] hover:underline">
                Full Audit Log →
              </Link>
            </div>
            <div className="divide-y divide-[var(--border-hairline)]">
              {(activityQuery.data ?? []).length === 0 ? (
                <p className="px-4 py-8 text-center font-mono text-xs text-[var(--text-muted)]">
                  No activity recorded yet.
                </p>
              ) : (
                activityQuery.data?.map((ev) => (
                  <div
                    key={ev.id}
                    className="flex flex-col justify-between gap-1 px-4 py-2.5 text-xs sm:flex-row sm:items-center"
                  >
                    <div className="flex items-center gap-2.5">
                      <span className="rounded border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--accent)]">
                        {ev.action}
                      </span>
                      <span className="text-[var(--text-secondary)]">
                        {ev.entity_type}
                        {ev.request_id ? (
                          <span className="ml-2 font-mono text-[10px] text-[var(--text-muted)]">
                            {ev.request_id}
                          </span>
                        ) : null}
                      </span>
                    </div>
                    <span className="font-mono text-[10px] tabular-nums text-[var(--text-muted)]">
                      {new Date(ev.created_at).toLocaleString()}
                    </span>
                  </div>
                ))
              )}
            </div>
          </section>
        </div>
      ) : null}
    </WorkspaceShell>
  );
}

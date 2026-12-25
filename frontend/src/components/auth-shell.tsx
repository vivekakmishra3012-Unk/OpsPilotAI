"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Moon, ShieldCheck, Sun } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { BrandMark } from "@/components/brand-mark";
import { useTheme } from "@/components/providers";
import { StatusBadge } from "@/components/status-badge";
import { fetchHealth } from "@/lib/api";

const ROLE_SUMMARIES = [
  { code: "org_admin", label: "Organization Admin", scope: "Governance, invites & RBAC" },
  { code: "maintenance_engineer", label: "Maintenance Engineer", scope: "Diagnostics & HITL approvals" },
  { code: "maintenance_technician", label: "Technician", scope: "Assigned work orders & reports" },
  { code: "plant_manager", label: "Plant Manager", scope: "Fleet health & downtime analytics" },
];

export function AuthShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  const { theme, toggleTheme } = useTheme();
  const healthQuery = useQuery({
    queryKey: ["health-auth"],
    queryFn: fetchHealth,
    refetchInterval: 20000,
  });

  const pgStatus = healthQuery.isLoading
    ? "loading"
    : healthQuery.isError
      ? "offline"
      : healthQuery.data?.data.dependencies.postgres?.status === "healthy"
        ? "healthy"
        : "unreachable";

  return (
    <div className="grid min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)] lg:grid-cols-12">
      {/* Left Industrial Context Rail */}
      <aside className="precision-grid hidden flex-col justify-between border-r border-[var(--border-hairline)] bg-[var(--bg-surface)] p-10 lg:col-span-5 lg:flex">
        <div className="flex items-center justify-between">
          <Link href="/" className="flex items-center gap-2.5">
            <BrandMark size={28} />
            <div>
              <p className="text-sm font-semibold tracking-tight">OpsPilot AI</p>
              <p className="font-mono text-[10px] text-[var(--text-muted)]">
                INDUSTRIAL OPERATIONS
              </p>
            </div>
          </Link>
          <StatusBadge
            status={pgStatus}
            customLabel={
              pgStatus === "healthy"
                ? "DB READY"
                : pgStatus === "loading"
                  ? "CHECKING DB"
                  : pgStatus === "offline"
                    ? "API OFFLINE"
                    : "DB PENDING"
            }
          />
        </div>

        <div className="space-y-6">
          <div className="space-y-2.5">
            <p className="font-mono text-[10px] uppercase tracking-widest text-[var(--accent)]">
              Multi-Tenant Workspace Access
            </p>
            <h2 className="text-2xl font-semibold tracking-tight">
              Isolated plant intelligence with role-enforced control.
            </h2>
            <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
              Every organization has isolated equipment, manuals, sensor datasets, and work orders.
              Passwords use memory-hard Argon2id hashing with short-lived JWTs and rotated HttpOnly
              refresh sessions.
            </p>
          </div>

          <div className="divide-y divide-[var(--border-hairline)] rounded border border-[var(--border-hairline)] bg-[var(--bg-canvas)]/70">
            {ROLE_SUMMARIES.map((r) => (
              <div key={r.code} className="flex items-center justify-between px-3.5 py-2.5">
                <div>
                  <p className="text-xs font-medium text-[var(--text-primary)]">{r.label}</p>
                  <p className="text-[11px] text-[var(--text-muted)]">{r.scope}</p>
                </div>
                <span className="font-mono text-[10px] text-[var(--text-muted)]">{r.code}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-2 font-mono text-[10px] text-[var(--text-muted)]">
          <ShieldCheck className="h-3.5 w-3.5 text-[var(--ok)]" />
          <span>Advisory platform · Human approval required for write actions</span>
        </div>
      </aside>

      {/* Right Form Surface */}
      <main className="flex flex-col lg:col-span-7">
        <div className="flex h-14 items-center justify-between border-b border-[var(--border-hairline)] px-4 sm:px-8">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-xs text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to overview
          </Link>

          <div className="flex items-center gap-2">
            <Link
              href="/console"
              className="rounded border border-[var(--border-hairline)] px-2.5 py-1 font-mono text-[10px] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
            >
              Control Room
            </Link>
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle color theme"
              className="inline-flex h-8 w-8 items-center justify-center rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
          </div>
        </div>

        <div className="flex flex-1 items-center justify-center p-6 sm:p-10">
          <div className="w-full max-w-md space-y-6">
            <div className="space-y-1.5">
              <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
              <p className="text-xs text-[var(--text-secondary)]">{subtitle}</p>
            </div>

            {pgStatus !== "healthy" && pgStatus !== "loading" && (
              <div className="rounded border border-[var(--warn)]/40 bg-[var(--warn-muted)] px-3.5 py-2.5 text-xs text-[var(--text-secondary)]">
                <span className="font-mono text-[10px] font-semibold uppercase text-[var(--warn)]">
                  Database Notice:{" "}
                </span>
                PostgreSQL is not currently reachable. Start Docker Compose or set{" "}
                <code className="font-mono text-[11px]">DATABASE_URL</code> and run{" "}
                <code className="font-mono text-[11px]">alembic upgrade head</code> before signing in.
              </div>
            )}

            {children}
          </div>
        </div>
      </main>
    </div>
  );
}

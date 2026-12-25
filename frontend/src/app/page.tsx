"use client";

import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  BookOpen,
  Cpu,
  Database,
  FileSearch,
  GitBranch,
  Moon,
  ShieldCheck,
  Sun,
} from "lucide-react";
import Link from "next/link";
import { BrandMark } from "@/components/brand-mark";
import { useTheme } from "@/components/providers";
import { StatusBadge } from "@/components/status-badge";
import { API_BASE_URL, fetchHealth } from "@/lib/api";

const WORKFLOW = [
  "Register equipment",
  "Upload manuals & sensor CSVs",
  "Run an investigation",
  "Approve the action",
  "Track the work order",
];

const PILLARS = [
  {
    code: "01",
    icon: FileSearch,
    title: "Hybrid Manual Retrieval",
    detail:
      "Qdrant dense vectors + PostgreSQL FTS lexical search fused with Reciprocal Rank Fusion, with source and page citations.",
  },
  {
    code: "02",
    icon: Cpu,
    title: "Deterministic Sensor Math",
    detail:
      "Pandas, NumPy, and scikit-learn anomaly detection (Z-score, IQR, Isolation Forest). Zero LLM arithmetic.",
  },
  {
    code: "03",
    icon: GitBranch,
    title: "Stateful LangGraph Engine",
    detail:
      "9-node diagnostic graph with evidence verification, bounded retries, and a human approval interrupt.",
  },
  {
    code: "04",
    icon: ShieldCheck,
    title: "Tenant & Role Isolation",
    detail:
      "Enforced organization scoping across SQL, Qdrant payload filters, file storage, and idempotent write tools.",
  },
];

export default function LandingPage() {
  const { theme, toggleTheme } = useTheme();
  const healthQuery = useQuery({
    queryKey: ["health-landing"],
    queryFn: fetchHealth,
    refetchInterval: 15000,
  });

  const badgeStatus = healthQuery.isLoading
    ? "loading"
    : healthQuery.isError
      ? "offline"
      : healthQuery.data?.data.status === "ok"
        ? "ok"
        : "degraded";

  const badgeLabel = healthQuery.isLoading
    ? "PROBING API"
    : healthQuery.isError
      ? "API OFFLINE"
      : healthQuery.data?.data.status === "ok"
        ? "STACK HEALTHY"
        : "API UP · DEPS PENDING";

  return (
    <div className="flex min-h-screen flex-col bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Top Bar */}
      <header className="sticky top-0 z-30 border-b border-[var(--border-hairline)] bg-[var(--bg-surface)]/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <BrandMark size={26} />
            <div className="flex items-baseline gap-2">
              <span className="text-sm font-semibold tracking-tight">OpsPilot AI</span>
              <span className="hidden font-mono text-[10px] text-[var(--text-muted)] sm:inline">
                v0.1.0
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div className="hidden sm:block">
              <StatusBadge status={badgeStatus} customLabel={badgeLabel} />
            </div>
            <Link
              href="/login"
              className="inline-flex h-8 items-center rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] px-2.5 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
            >
              Sign In
            </Link>
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle color theme"
              className="inline-flex h-8 w-8 items-center justify-center rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
            <Link
              href="/console"
              className="inline-flex h-8 items-center gap-1.5 rounded border border-[var(--accent)]/40 bg-[var(--accent-muted)] px-3 text-xs font-medium text-[var(--accent)] transition-colors hover:bg-[var(--accent)]/20"
            >
              Console
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1">
        {/* Hero */}
        <section className="precision-grid border-b border-[var(--border-hairline)]">
          <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-24">
            <div className="max-w-3xl space-y-6">
              <div className="inline-flex items-center gap-2 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1 font-mono text-[11px] text-[var(--text-secondary)]">
                <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)]" />
                INDUSTRIAL OPERATIONS &amp; PREDICTIVE MAINTENANCE INTELLIGENCE
              </div>

              <h1 className="text-3xl font-semibold tracking-tight text-[var(--text-primary)] sm:text-5xl sm:leading-[1.12]">
                Evidence-backed diagnostics for plant engineering teams.
              </h1>

              <p className="max-w-2xl text-sm leading-relaxed text-[var(--text-secondary)] sm:text-base">
                OpsPilot AI connects equipment manuals, historical incident logs, and deterministic
                sensor analytics inside one multi-tenant workspace—with explicit citations, human
                approval gates, and zero autonomous machine control.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Link
                  href="/console"
                  className="inline-flex h-10 items-center gap-2 rounded bg-[var(--text-primary)] px-4 text-xs font-semibold text-[var(--bg-canvas)] transition-opacity hover:opacity-90"
                >
                  Launch Control Room
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
                <a
                  href={`${API_BASE_URL}/docs`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex h-10 items-center gap-2 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-4 text-xs font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--bg-elevated)]"
                >
                  <BookOpen className="h-3.5 w-3.5 text-[var(--text-secondary)]" />
                  API Docs
                </a>
                {healthQuery.data && (
                  <span className="font-mono text-[11px] text-[var(--text-muted)] tabular-nums">
                    API RTT: {healthQuery.data.apiRoundTripMs} ms
                  </span>
                )}
              </div>
            </div>
          </div>
        </section>

        {/* Workflow */}
        <section className="mx-auto max-w-6xl px-4 pt-10 sm:px-6">
          <ol className="grid gap-3 sm:grid-cols-5">
            {WORKFLOW.map((step, i) => (
              <li
                key={step}
                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3"
              >
                <span className="font-mono text-[11px] text-[var(--accent)]">STEP {i + 1}</span>
                <p className="mt-1 text-xs font-medium">{step}</p>
              </li>
            ))}
          </ol>
        </section>

        {/* Architecture Pillars */}
        <section className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
          <div className="mb-6 flex items-baseline justify-between">
            <h2 className="font-mono text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
              System Architecture Modules
            </h2>
            <span className="font-mono text-[11px] text-[var(--text-muted)]">
              Modular Monolith · Advisory Only
            </span>
          </div>

          <div className="grid gap-px overflow-hidden rounded border border-[var(--border-hairline)] bg-[var(--border-hairline)] sm:grid-cols-2 lg:grid-cols-4">
            {PILLARS.map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.code}
                  className="flex flex-col justify-between bg-[var(--bg-surface)] p-5 transition-colors hover:bg-[var(--bg-elevated)]"
                >
                  <div>
                    <div className="mb-4 flex items-center justify-between">
                      <Icon className="h-4 w-4 text-[var(--accent)]" />
                      <span className="font-mono text-[10px] text-[var(--text-muted)]">
                        {item.code}
                      </span>
                    </div>
                    <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                      {item.title}
                    </h3>
                    <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                      {item.detail}
                    </p>
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Live Telemetry Preview Strip */}
        <section className="mx-auto max-w-6xl px-4 pb-16 sm:px-6">
          <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5">
            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
              <div className="flex items-start gap-3">
                <Database className="mt-0.5 h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                <div>
                  <h3 className="text-sm font-medium text-[var(--text-primary)]">
                    Live Dependency Status (No Hardcoded Metrics)
                  </h3>
                  <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
                    Every indicator queries <code className="font-mono text-[11px]">GET /api/v1/health</code>{" "}
                    directly. Unreachable local containers report honestly until started.
                  </p>
                </div>
              </div>
              <Link
                href="/console"
                className="inline-flex shrink-0 items-center gap-1.5 font-mono text-xs font-medium text-[var(--accent)] hover:underline"
              >
                Inspect live probes
                <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-[var(--border-hairline)] bg-[var(--bg-surface)] py-4">
        <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-2 px-4 font-mono text-[11px] text-[var(--text-muted)] sm:flex-row sm:items-center sm:px-6">
          <span>OpsPilot AI · Industrial Maintenance Intelligence</span>
          <span>Safety Boundary: Human-in-the-loop required for all work order actions</span>
        </div>
      </footer>
    </div>
  );
}

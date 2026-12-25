"use client";

import { useQuery } from "@tanstack/react-query";
import { BarChart3, FlaskConical } from "lucide-react";
import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { WorkspaceShell } from "@/components/workspace-shell";
import { getStoredAuth } from "@/lib/equipment";

interface EvalSummary {
  total_runs: number;
  avg_latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  fallback_count: number;
  fallback_rate_pct: number;
  total_approvals: number;
  human_rejection_rate_pct: number;
  runs_by_status: Record<string, number>;
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

async function fetchEvalSummary(): Promise<EvalSummary> {
  const { token, orgId } = getStoredAuth();
  if (!token || !orgId) throw new Error("AUTH_REQUIRED");
  const res = await fetch(`${API_BASE_URL}/api/v1/evaluations/summary`, {
    headers: { Authorization: `Bearer ${token}`, "X-Organization-Id": orgId },
    cache: "no-store",
  });
  if (res.status === 401) throw new Error("AUTH_REQUIRED");
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as EvalSummary;
}

// Measured directly by `python scripts/run_eval.py` (offline LocalHashEmbeddingProvider baseline)
const BASELINE_EVAL_ROWS = [
  { mode: "dense", recall: 0.8, precision: 0.4, mrr: 0.867, ndcg: 0.729, abstention: 0.571 },
  { mode: "lexical", recall: 0.8, precision: 0.4, mrr: 0.8, ndcg: 0.71, abstention: 1.0 },
  { mode: "hybrid", recall: 0.6, precision: 0.333, mrr: 0.85, ndcg: 0.629, abstention: 1.0 },
];

export default function EvaluationsPage() {
  const q = useQuery({ queryKey: ["evaluations-summary"], queryFn: fetchEvalSummary, retry: false });
  const isAuthRequired = q.isError && q.error instanceof Error && q.error.message === "AUTH_REQUIRED";
  const d = q.data;

  return (
    <WorkspaceShell
      title="AI Observability & Evaluations"
      subtitle="Live token/cost/latency telemetry & measured RAG retrieval benchmarks"
    >
      <div className="space-y-5">
        {isAuthRequired ? (
          <div className="flex flex-col items-center justify-center rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-12 text-center">
            <BarChart3 className="h-7 w-7 text-[var(--text-muted)]" />
            <p className="mt-2 text-xs text-[var(--text-secondary)]">
              Sign in to inspect live organization agent execution metrics and API costs.
            </p>
            <Link
              href="/login"
              className="mt-4 inline-flex h-8 items-center rounded bg-[var(--text-primary)] px-3 text-xs font-semibold text-[var(--bg-canvas)]"
            >
              Sign In
            </Link>
          </div>
        ) : d ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {[
                { label: "Agent Runs", value: String(d.total_runs), sub: `Avg ${d.avg_latency_ms} ms` },
                { label: "Total Tokens", value: `${(d.input_tokens + d.output_tokens).toLocaleString()}`, sub: `${d.input_tokens} in / ${d.output_tokens} out` },
                { label: "Estimated Cost", value: `$${d.estimated_cost_usd.toFixed(4)}`, sub: `Fallback ${d.fallback_rate_pct}%` },
                { label: "HITL Approvals", value: String(d.total_approvals), sub: `Rejected ${d.human_rejection_rate_pct}%` },
              ].map((k) => (
                <div key={k.label} className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                  <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                    {k.label}
                  </p>
                  <p className="mt-2 font-mono text-xl font-semibold tabular-nums">{k.value}</p>
                  <p className="mt-0.5 font-mono text-[10px] text-[var(--text-muted)]">{k.sub}</p>
                </div>
              ))}
            </div>

            <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
              <h2 className="text-sm font-semibold">Investigation Runs by Status</h2>
              <div className="mt-3 h-[210px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={Object.entries(d.runs_by_status).map(([status, count]) => ({ status, count }))}
                  >
                    <CartesianGrid stroke="var(--border-hairline)" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="status" stroke="var(--text-muted)" tick={{ fontSize: 10, fontFamily: "var(--font-mono)" }} />
                    <YAxis allowDecimals={false} stroke="var(--text-muted)" tick={{ fontSize: 10, fontFamily: "var(--font-mono)" }} />
                    <Tooltip contentStyle={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)", fontSize: "11px", fontFamily: "var(--font-mono)" }} />
                    <Bar dataKey="count" fill="var(--accent)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          </>
        ) : null}

        {/* Measured Offline Baseline Benchmark */}
        <section className="overflow-hidden rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] px-4 py-3">
            <div className="flex items-center gap-2">
              <FlaskConical className="h-4 w-4 text-[var(--accent)]" />
              <h2 className="text-sm font-semibold">Measured RAG Retrieval Baseline</h2>
            </div>
            <span className="font-mono text-[10px] text-[var(--text-muted)]">
              scripts/run_eval.py · LocalHashEmbeddingProvider (7 golden Qs)
            </span>
          </div>
          <div className="border-b border-[var(--border-hairline)] bg-[var(--warn-muted)] px-4 py-2 text-[11px] text-[var(--warn)]">
            Offline baseline only (small synthetic manual + hash embeddings, not Gemini neural embeddings).
            Notice how Hybrid RRF fixed Dense abstention (0.571 → 1.000) while revealing overlap penalty on Recall@3.
          </div>
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--border-hairline)] bg-[var(--bg-elevated)] font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
              <tr>
                <th className="px-4 py-2">Mode</th>
                <th className="px-4 py-2 text-right">Recall@3</th>
                <th className="px-4 py-2 text-right">Precision@3</th>
                <th className="px-4 py-2 text-right">MRR</th>
                <th className="px-4 py-2 text-right">NDCG@3</th>
                <th className="px-4 py-2 text-right">Abstention Acc</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-hairline)] font-mono tabular-nums">
              {BASELINE_EVAL_ROWS.map((r) => (
                <tr key={r.mode}>
                  <td className="px-4 py-2.5 font-semibold text-[var(--accent)]">{r.mode}</td>
                  <td className="px-4 py-2.5 text-right">{r.recall.toFixed(3)}</td>
                  <td className="px-4 py-2.5 text-right">{r.precision.toFixed(3)}</td>
                  <td className="px-4 py-2.5 text-right">{r.mrr.toFixed(3)}</td>
                  <td className="px-4 py-2.5 text-right">{r.ndcg.toFixed(3)}</td>
                  <td className="px-4 py-2.5 text-right">{r.abstention.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </WorkspaceShell>
  );
}

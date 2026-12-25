"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  GitBranch,
  Play,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { StatusBadge } from "@/components/status-badge";
import { WorkspaceShell } from "@/components/workspace-shell";
import { fetchEquipmentList } from "@/lib/equipment";
import {
  decideApproval,
  fetchApprovals,
  fetchInvestigations,
  startInvestigation,
  type ApprovalItem,
} from "@/lib/investigations";

function badgeStatusFor(s: string): "healthy" | "degraded" | "unreachable" | "in_progress" | "planned" {
  if (s === "completed" || s === "approved" || s === "approved_with_edits") return "healthy";
  if (s === "awaiting_approval" || s === "pending") return "degraded";
  if (s === "rejected" || s === "failed") return "unreachable";
  if (s === "running") return "in_progress";
  return "planned";
}

export default function InvestigationsPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<"runs" | "approvals">("runs");
  const [query, setQuery] = useState("");
  const [eqId, setEqId] = useState("");
  const [proposeWo, setProposeWo] = useState(true);
  const [runError, setRunError] = useState<string | null>(null);
  const [approvalError, setApprovalError] = useState<string | null>(null);

  const runsQuery = useQuery({
    queryKey: ["investigations"],
    queryFn: fetchInvestigations,
    retry: false,
  });

  const approvalsQuery = useQuery({
    queryKey: ["approvals"],
    queryFn: () => fetchApprovals(),
    retry: false,
  });

  const eqQuery = useQuery({
    queryKey: ["equipment-select-inv"],
    queryFn: () => fetchEquipmentList({ page: 1, pageSize: 50 }),
    retry: false,
  });

  const startMut = useMutation({
    mutationFn: startInvestigation,
    onSuccess: (res) => {
      setQuery("");
      setRunError(null);
      queryClient.invalidateQueries({ queryKey: ["investigations"] });
      queryClient.invalidateQueries({ queryKey: ["approvals"] });
      if (res.status === "awaiting_approval") setTab("approvals");
    },
    onError: (err) => setRunError(err instanceof Error ? err.message : "Investigation failed."),
  });

  const decideMut = useMutation({
    mutationFn: ({ id, decision, edits, note }: {
      id: string;
      decision: "approved" | "approved_with_edits" | "rejected";
      edits?: Record<string, string>;
      note?: string;
    }) => decideApproval(id, { decision, edits, note }),
    onSuccess: () => {
      setApprovalError(null);
      queryClient.invalidateQueries({ queryKey: ["approvals"] });
      queryClient.invalidateQueries({ queryKey: ["investigations"] });
    },
    onError: (err) => setApprovalError(err instanceof Error ? err.message : "Decision failed."),
  });

  function handleStart(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (query.trim().length < 4) return;
    setRunError(null);
    startMut.mutate({
      query: query.trim(),
      equipment_id: eqId || null,
      propose_work_order: proposeWo,
    });
  }

  const pendingCount = (approvalsQuery.data ?? []).filter((a) => a.status === "pending").length;
  const isAuthRequired =
    runsQuery.isError && runsQuery.error instanceof Error && runsQuery.error.message === "AUTH_REQUIRED";

  return (
    <WorkspaceShell
      title="LangGraph Investigations & HITL Approvals"
      subtitle="Stateful 9-node diagnostic workflow with durable interrupts & idempotent execution"
    >
      {isAuthRequired ? (
        <div className="flex flex-col items-center justify-center rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-16 text-center">
          <GitBranch className="h-8 w-8 text-[var(--text-muted)]" />
          <h2 className="mt-3 text-sm font-semibold">Sign in to run investigations</h2>
          <p className="mt-1 max-w-md text-xs text-[var(--text-secondary)]">
            Investigation graphs, node traces, and approval decisions are audited and strictly
            role-enforced per organization.
          </p>
          <Link
            href="/login"
            className="mt-5 inline-flex h-9 items-center rounded bg-[var(--text-primary)] px-4 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90"
          >
            Sign In
          </Link>
        </div>
      ) : (
        <div className="space-y-4">
          {/* Runner Card */}
          <form
            onSubmit={handleStart}
            className="space-y-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4"
          >
            <div className="flex items-center justify-between">
              <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--accent)]">
                New Stateful Investigation
              </span>
              <label className="inline-flex cursor-pointer items-center gap-2 font-mono text-[10px] text-[var(--text-secondary)]">
                <input
                  type="checkbox"
                  checked={proposeWo}
                  onChange={(e) => setProposeWo(e.target.checked)}
                />
                Propose Work Order (HITL gate)
              </label>
            </div>
            {runError && (
              <div className="flex items-center gap-2 rounded border border-[var(--err)]/40 bg-[var(--err-muted)] px-3 py-2 text-xs text-[var(--err)]">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                {runError}
              </div>
            )}
            <div className="flex flex-col gap-2 lg:flex-row">
              <select
                value={eqId}
                onChange={(e) => setEqId(e.target.value)}
                aria-label="Target equipment"
                className="h-9 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 font-mono text-xs focus:border-[var(--accent)] focus:outline-none lg:w-64"
              >
                <option value="">All / Unspecified Asset</option>
                {(eqQuery.data?.items ?? []).map((eq) => (
                  <option key={eq.id} value={eq.id}>
                    {eq.equipment_code} · {eq.name}
                  </option>
                ))}
              </select>
              <input
                required
                minLength={4}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Describe symptom or investigation goal (e.g. Unusual radial vibration on M-102)..."
                className="h-9 flex-1 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs focus:border-[var(--accent)] focus:outline-none"
              />
              <button
                type="submit"
                disabled={startMut.isPending}
                className="inline-flex h-9 items-center justify-center gap-1.5 rounded bg-[var(--text-primary)] px-4 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90 disabled:opacity-60"
              >
                <Play className="h-3.5 w-3.5" />
                {startMut.isPending ? "Executing..." : "Run Graph"}
              </button>
            </div>
          </form>

          {/* Tabs */}
          <div className="flex gap-1 border-b border-[var(--border-hairline)]">
            <button
              type="button"
              onClick={() => setTab("runs")}
              className={`inline-flex items-center gap-1.5 border-b-2 px-3.5 py-2 text-xs font-medium ${
                tab === "runs"
                  ? "border-[var(--accent)] text-[var(--accent)]"
                  : "border-transparent text-[var(--text-secondary)]"
              }`}
            >
              <GitBranch className="h-3.5 w-3.5" />
              Execution Traces ({runsQuery.data?.length ?? 0})
            </button>
            <button
              type="button"
              onClick={() => setTab("approvals")}
              className={`inline-flex items-center gap-1.5 border-b-2 px-3.5 py-2 text-xs font-medium ${
                tab === "approvals"
                  ? "border-[var(--accent)] text-[var(--accent)]"
                  : "border-transparent text-[var(--text-secondary)]"
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              Approval Queue ({pendingCount} pending)
            </button>
          </div>

          {tab === "runs" && (
            <div className="space-y-3">
              {(runsQuery.data ?? []).length === 0 && (
                <div className="rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] p-12 text-center text-xs text-[var(--text-muted)]">
                  No investigations executed yet. Start a run above to inspect live LangGraph node
                  traces.
                </div>
              )}
              {runsQuery.data?.map((run) => (
                <article
                  key={run.id}
                  className="space-y-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <StatusBadge status={badgeStatusFor(run.status)} customLabel={run.status.toUpperCase()} />
                      <span className="text-xs font-semibold">{run.user_query}</span>
                    </div>
                    <span className="font-mono text-[10px] tabular-nums text-[var(--text-muted)]">
                      {run.thread_id} · {run.latency_ms ?? 0} ms
                    </span>
                  </div>

                  {/* Visual Node Trace Stepper */}
                  <div className="flex flex-wrap gap-1.5">
                    {run.node_trace.map((step, i) => (
                      <div
                        key={`${run.id}-${i}`}
                        className="rounded border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-2 py-1 font-mono text-[10px]"
                      >
                        <span className="font-semibold text-[var(--accent)]">{step.node}</span>
                        <span className="ml-1.5 text-[var(--text-muted)]">{step.duration_ms}ms</span>
                        <span className="ml-1.5 text-[var(--text-secondary)]">{step.detail}</span>
                      </div>
                    ))}
                  </div>

                  {run.result_snapshot?.recommendation && (
                    <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3 text-xs">
                      <p className="text-[var(--text-primary)]">
                        {run.result_snapshot.recommendation.incident_summary}
                      </p>
                      <p className="mt-1 font-mono text-[10px] text-[var(--text-muted)]">
                        Severity: {run.result_snapshot.recommendation.severity ?? "—"} · Confidence:{" "}
                        {run.result_snapshot.recommendation.confidence ?? "—"} —{" "}
                        {run.result_snapshot.recommendation.confidence_basis}
                      </p>
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}

          {tab === "approvals" && (
            <div className="space-y-3">
              {approvalError && (
                <div className="rounded border border-[var(--err)]/40 bg-[var(--err-muted)] px-3 py-2 text-xs text-[var(--err)]">
                  {approvalError}
                </div>
              )}
              {(approvalsQuery.data ?? []).length === 0 && (
                <div className="rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] p-12 text-center text-xs text-[var(--text-muted)]">
                  Approval queue is empty. AI-proposed work orders pause here before execution.
                </div>
              )}
              {approvalsQuery.data?.map((item) => (
                <ApprovalCard
                  key={item.id}
                  item={item}
                  busy={decideMut.isPending}
                  onDecide={(decision, edits, note) =>
                    decideMut.mutate({ id: item.id, decision, edits, note })
                  }
                />
              ))}
            </div>
          )}
        </div>
      )}
    </WorkspaceShell>
  );
}

function ApprovalCard({
  item,
  busy,
  onDecide,
}: {
  item: ApprovalItem;
  busy: boolean;
  onDecide: (
    decision: "approved" | "approved_with_edits" | "rejected",
    edits?: Record<string, string>,
    note?: string,
  ) => void;
}) {
  const [priority, setPriority] = useState(item.proposed_payload.priority ?? "medium");
  const [note, setNote] = useState("");
  const isPending = item.status === "pending";

  return (
    <article className="space-y-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <StatusBadge status={badgeStatusFor(item.status)} customLabel={item.status.toUpperCase()} />
          <span className="font-mono text-[10px] uppercase text-[var(--accent)]">
            {item.action_type}
          </span>
        </div>
        <span className="font-mono text-[10px] text-[var(--text-muted)]">
          Key: {item.proposed_payload.idempotency_key?.slice(0, 12) ?? "—"}…
        </span>
      </div>

      <div>
        <h3 className="text-sm font-semibold text-[var(--text-primary)]">
          {item.proposed_payload.title ?? "Proposed Action"}
        </h3>
        <p className="mt-1 text-xs text-[var(--text-secondary)]">
          {item.proposed_payload.description}
        </p>
      </div>

      {isPending ? (
        <div className="flex flex-col gap-2 border-t border-[var(--border-hairline)] pt-3 sm:flex-row sm:items-center">
          <select
            value={priority}
            onChange={(e) => setPriority(e.target.value)}
            aria-label="Override priority"
            className="h-8 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2 font-mono text-xs"
          >
            <option value="low">low</option>
            <option value="medium">medium</option>
            <option value="high">high</option>
            <option value="critical">critical</option>
          </select>
          <input
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Reviewer note (optional)..."
            className="h-8 flex-1 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 text-xs"
          />
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              onDecide(
                priority !== (item.proposed_payload.priority ?? "medium")
                  ? "approved_with_edits"
                  : "approved",
                priority !== (item.proposed_payload.priority ?? "medium") ? { priority } : undefined,
                note || undefined,
              )
            }
            className="inline-flex h-8 items-center gap-1 rounded bg-[var(--ok)] px-3 text-xs font-semibold text-white hover:opacity-90 disabled:opacity-60"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            Approve
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onDecide("rejected", undefined, note || undefined)}
            className="inline-flex h-8 items-center gap-1 rounded border border-[var(--err)]/40 bg-[var(--err-muted)] px-3 text-xs font-semibold text-[var(--err)] hover:opacity-90 disabled:opacity-60"
          >
            <XCircle className="h-3.5 w-3.5" />
            Reject
          </button>
        </div>
      ) : (
        <p className="border-t border-[var(--border-hairline)] pt-2 font-mono text-[10px] text-[var(--text-muted)]">
          Decided {item.decided_at ? new Date(item.decided_at).toLocaleString() : ""}
          {item.decision_note ? ` · Note: ${item.decision_note}` : ""}
        </p>
      )}
    </article>
  );
}

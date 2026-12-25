"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, AlertTriangle, Download, Plus, X } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { StatusBadge } from "@/components/status-badge";
import { WorkspaceShell } from "@/components/workspace-shell";
import { fetchEquipmentList } from "@/lib/equipment";
import {
  createIncident,
  downloadIncidentsCsv,
  fetchIncidents,
  updateIncident,
  type IncidentItem,
} from "@/lib/operations";

function sevBadge(s: string): "healthy" | "degraded" | "unreachable" {
  if (s === "critical" || s === "high") return "unreachable";
  if (s === "medium") return "degraded";
  return "healthy";
}

export default function IncidentsPage() {
  const queryClient = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [eqId, setEqId] = useState("");
  const [title, setTitle] = useState("");
  const [desc, setDesc] = useState("");
  const [severity, setSeverity] = useState("high");
  const [downtime, setDowntime] = useState("0");
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [active, setActive] = useState<IncidentItem | null>(null);
  const [rootCause, setRootCause] = useState("");
  const [corrective, setCorrective] = useState("");

  const listQuery = useQuery({ queryKey: ["incidents"], queryFn: fetchIncidents, retry: false });
  const eqQuery = useQuery({
    queryKey: ["equipment-select-inc"],
    queryFn: () => fetchEquipmentList({ page: 1, pageSize: 50 }),
    retry: false,
  });

  const createMut = useMutation({
    mutationFn: createIncident,
    onSuccess: () => {
      setShowCreate(false);
      setTitle("");
      setDesc("");
      setDowntime("0");
      setErrMsg(null);
      queryClient.invalidateQueries({ queryKey: ["incidents"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
    onError: (e) => setErrMsg(e instanceof Error ? e.message : "Create failed."),
  });

  const updateMut = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Parameters<typeof updateIncident>[1] }) =>
      updateIncident(id, payload),
    onSuccess: () => {
      setActive(null);
      setErrMsg(null);
      queryClient.invalidateQueries({ queryKey: ["incidents"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
    onError: (e) => setErrMsg(e instanceof Error ? e.message : "Transition failed."),
  });

  function handleCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    createMut.mutate({
      equipment_id: eqId,
      title: title.trim(),
      description: desc.trim(),
      severity,
      downtime_minutes: Number(downtime) || 0,
    });
  }

  const isAuthRequired =
    listQuery.isError && listQuery.error instanceof Error && listQuery.error.message === "AUTH_REQUIRED";

  return (
    <WorkspaceShell
      title="Incident Center"
      subtitle="Enforced lifecycle: open → investigating → in_progress → resolved → closed"
      actions={
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => downloadIncidentsCsv().catch((e) => setErrMsg(String(e)))}
            className="inline-flex h-8 items-center gap-1.5 rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] px-2.5 text-xs hover:border-[var(--border-strong)]"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </button>
          <button
            type="button"
            onClick={() => setShowCreate(true)}
            className="inline-flex h-8 items-center gap-1.5 rounded bg-[var(--text-primary)] px-3 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90"
          >
            <Plus className="h-3.5 w-3.5" />
            Log Incident
          </button>
        </div>
      }
    >
      {isAuthRequired ? (
        <div className="flex flex-col items-center justify-center rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-16 text-center">
          <AlertTriangle className="h-8 w-8 text-[var(--text-muted)]" />
          <h2 className="mt-3 text-sm font-semibold">Sign in to manage plant incidents</h2>
          <Link
            href="/login"
            className="mt-5 inline-flex h-9 items-center rounded bg-[var(--text-primary)] px-4 text-xs font-semibold text-[var(--bg-canvas)]"
          >
            Sign In
          </Link>
        </div>
      ) : (
        <div className="space-y-4">
          {errMsg && (
            <div className="flex items-center gap-2 rounded border border-[var(--err)]/40 bg-[var(--err-muted)] px-3 py-2 text-xs text-[var(--err)]">
              <AlertCircle className="h-4 w-4 shrink-0" />
              {errMsg}
            </div>
          )}

          <div className="overflow-hidden rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--border-hairline)] bg-[var(--bg-elevated)] font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                <tr>
                  <th className="px-4 py-2.5">Code</th>
                  <th className="px-4 py-2.5">Title</th>
                  <th className="px-4 py-2.5">Severity</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="hidden px-4 py-2.5 text-right sm:table-cell">Downtime</th>
                  <th className="px-4 py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-hairline)]">
                {(listQuery.data ?? []).length === 0 && !listQuery.isLoading && (
                  <tr>
                    <td colSpan={6} className="px-4 py-12 text-center font-mono text-[var(--text-muted)]">
                      No incidents logged yet.
                    </td>
                  </tr>
                )}
                {listQuery.data?.map((inc) => (
                  <tr key={inc.id} className="hover:bg-[var(--bg-elevated)]/55">
                    <td className="px-4 py-3 font-mono font-semibold text-[var(--accent)]">
                      {inc.incident_code}
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-[var(--text-primary)]">{inc.title}</p>
                      {inc.data_origin === "synthetic_demo" && (
                        <span className="font-mono text-[9px] text-[var(--warn)]">DEMO DATA</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={sevBadge(inc.severity)} customLabel={inc.severity.toUpperCase()} />
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] uppercase text-[var(--text-secondary)]">
                      {inc.status}
                    </td>
                    <td className="hidden px-4 py-3 text-right font-mono tabular-nums text-[var(--text-secondary)] sm:table-cell">
                      {inc.downtime_minutes}m
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => {
                          setActive(inc);
                          setRootCause(inc.root_cause ?? "");
                          setCorrective(inc.corrective_action ?? "");
                        }}
                        className="rounded border border-[var(--border-strong)] px-2 py-1 font-mono text-[10px] hover:border-[var(--accent)] hover:text-[var(--accent)]"
                      >
                        Manage
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div className="w-full max-w-md rounded border border-[var(--border-strong)] bg-[var(--bg-surface)]">
            <div className="flex h-12 items-center justify-between border-b border-[var(--border-hairline)] px-4">
              <h2 className="text-sm font-semibold">Log Incident</h2>
              <button type="button" onClick={() => setShowCreate(false)}>
                <X className="h-4 w-4 text-[var(--text-muted)]" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3 p-4">
              <select
                required
                value={eqId}
                onChange={(e) => setEqId(e.target.value)}
                className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 text-xs"
              >
                <option value="">Select equipment...</option>
                {(eqQuery.data?.items ?? []).map((eq) => (
                  <option key={eq.id} value={eq.id}>
                    {eq.equipment_code} · {eq.name}
                  </option>
                ))}
              </select>
              <input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Incident title"
                className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs"
              />
              <textarea
                required
                rows={3}
                value={desc}
                onChange={(e) => setDesc(e.target.value)}
                placeholder="Observed symptoms..."
                className="w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] p-2.5 text-xs"
              />
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={severity}
                  onChange={(e) => setSeverity(e.target.value)}
                  className="h-9 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 text-xs"
                >
                  <option value="low">low</option>
                  <option value="medium">medium</option>
                  <option value="high">high</option>
                  <option value="critical">critical</option>
                </select>
                <input
                  type="number"
                  min={0}
                  value={downtime}
                  onChange={(e) => setDowntime(e.target.value)}
                  placeholder="Downtime (min)"
                  className="h-9 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 font-mono text-xs"
                />
              </div>
              <button
                type="submit"
                disabled={createMut.isPending}
                className="h-9 w-full rounded bg-[var(--text-primary)] text-xs font-semibold text-[var(--bg-canvas)]"
              >
                Create Incident
              </button>
            </form>
          </div>
        </div>
      )}

      {active && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div className="w-full max-w-md space-y-3 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] p-4">
            <div className="flex items-center justify-between">
              <h2 className="font-mono text-xs font-semibold text-[var(--accent)]">
                {active.incident_code} · {active.status.toUpperCase()}
              </h2>
              <button type="button" onClick={() => setActive(null)}>
                <X className="h-4 w-4 text-[var(--text-muted)]" />
              </button>
            </div>
            <p className="text-xs font-semibold">{active.title}</p>
            <input
              value={rootCause}
              onChange={(e) => setRootCause(e.target.value)}
              placeholder="Root cause (required before resolve)"
              className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs"
            />
            <input
              value={corrective}
              onChange={(e) => setCorrective(e.target.value)}
              placeholder="Corrective action (required before resolve)"
              className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs"
            />
            <div className="flex flex-wrap gap-2 pt-1">
              {(["investigating", "in_progress", "resolved", "closed"] as const).map((next) => (
                <button
                  key={next}
                  type="button"
                  onClick={() =>
                    updateMut.mutate({
                      id: active.id,
                      payload: {
                        status: next,
                        root_cause: rootCause || undefined,
                        corrective_action: corrective || undefined,
                      },
                    })
                  }
                  className="rounded border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-2.5 py-1.5 font-mono text-[10px] uppercase hover:border-[var(--accent)] hover:text-[var(--accent)]"
                >
                  → {next}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </WorkspaceShell>
  );
}

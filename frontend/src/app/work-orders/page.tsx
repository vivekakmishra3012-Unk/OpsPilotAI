"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Plus, Wrench, X } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { StatusBadge } from "@/components/status-badge";
import { WorkspaceShell } from "@/components/workspace-shell";
import { fetchEquipmentList } from "@/lib/equipment";
import {
  assignTechnician,
  createWorkOrder,
  fetchWorkOrders,
  updateWorkOrder,
  type WorkOrderItem,
} from "@/lib/operations";
import { fetchOrgMembers } from "@/lib/workspace";

function statusTone(s: string): "healthy" | "degraded" | "unreachable" | "in_progress" | "planned" {
  if (s === "completed") return "healthy";
  if (s === "in_progress") return "in_progress";
  if (s === "assigned") return "degraded";
  if (s === "cancelled") return "unreachable";
  return "planned";
}

export default function WorkOrdersPage() {
  const queryClient = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [active, setActive] = useState<WorkOrderItem | null>(null);
  const [eqId, setEqId] = useState("");
  const [title, setTitle] = useState("");
  const [desc, setDesc] = useState("");
  const [priority, setPriority] = useState("medium");
  const [workNotes, setWorkNotes] = useState("");
  const [actualRoot, setActualRoot] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const woQuery = useQuery({ queryKey: ["work-orders"], queryFn: fetchWorkOrders, retry: false });
  const eqQuery = useQuery({
    queryKey: ["equipment-select-wo"],
    queryFn: () => fetchEquipmentList({ page: 1, pageSize: 50 }),
    retry: false,
  });
  const membersQuery = useQuery({
    queryKey: ["org-members-wo"],
    queryFn: fetchOrgMembers,
    retry: false,
  });

  const createMut = useMutation({
    mutationFn: createWorkOrder,
    onSuccess: () => {
      setShowCreate(false);
      setTitle("");
      setDesc("");
      setErrMsg(null);
      queryClient.invalidateQueries({ queryKey: ["work-orders"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
    onError: (e) => setErrMsg(e instanceof Error ? e.message : "Failed to create work order."),
  });

  const updateMut = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Parameters<typeof updateWorkOrder>[1] }) =>
      updateWorkOrder(id, payload),
    onSuccess: () => {
      setActive(null);
      setErrMsg(null);
      queryClient.invalidateQueries({ queryKey: ["work-orders"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
    onError: (e) => setErrMsg(e instanceof Error ? e.message : "Update failed."),
  });

  const assignMut = useMutation({
    mutationFn: ({ id, userId }: { id: string; userId: string }) => assignTechnician(id, userId),
    onSuccess: () => {
      setErrMsg(null);
      queryClient.invalidateQueries({ queryKey: ["work-orders"] });
    },
    onError: (e) => setErrMsg(e instanceof Error ? e.message : "Assignment failed."),
  });

  function handleCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    createMut.mutate({
      equipment_id: eqId || null,
      title: title.trim(),
      description: desc.trim(),
      priority,
    });
  }

  const isAuthRequired =
    woQuery.isError && woQuery.error instanceof Error && woQuery.error.message === "AUTH_REQUIRED";

  return (
    <WorkspaceShell
      title="Maintenance Work Orders"
      subtitle="Manual & human-approved AI work orders with technician assignment & root cause logging"
      actions={
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="inline-flex h-8 items-center gap-1.5 rounded bg-[var(--text-primary)] px-3 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90"
        >
          <Plus className="h-3.5 w-3.5" />
          New Work Order
        </button>
      }
    >
      {isAuthRequired ? (
        <div className="flex flex-col items-center justify-center rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-16 text-center">
          <Wrench className="h-8 w-8 text-[var(--text-muted)]" />
          <h2 className="mt-3 text-sm font-semibold">Sign in to manage work orders</h2>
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
                  <th className="px-4 py-2.5">WO Code</th>
                  <th className="px-4 py-2.5">Title &amp; Origin</th>
                  <th className="px-4 py-2.5">Priority</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="hidden px-4 py-2.5 sm:table-cell text-right">Assigned</th>
                  <th className="px-4 py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-hairline)]">
                {(woQuery.data ?? []).length === 0 && !woQuery.isLoading && (
                  <tr>
                    <td colSpan={6} className="px-4 py-12 text-center font-mono text-[var(--text-muted)]">
                      No work orders yet. Approve an AI investigation or create one above.
                    </td>
                  </tr>
                )}
                {woQuery.data?.map((wo) => (
                  <tr key={wo.id} className="hover:bg-[var(--bg-elevated)]/55">
                    <td className="px-4 py-3 font-mono font-semibold text-[var(--accent)]">
                      {wo.work_order_code}
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-[var(--text-primary)]">{wo.title}</p>
                      {wo.ai_generated && (
                        <span className="font-mono text-[9px] text-[var(--accent)]">
                          HUMAN-APPROVED AI WO
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] uppercase text-[var(--text-secondary)]">
                      {wo.priority}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={statusTone(wo.status)} customLabel={wo.status.toUpperCase()} />
                    </td>
                    <td className="hidden px-4 py-3 text-right font-mono tabular-nums sm:table-cell">
                      {wo.assignee_ids.length}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => {
                          setActive(wo);
                          setWorkNotes(wo.work_performed ?? "");
                          setActualRoot(wo.actual_root_cause ?? "");
                          setAssigneeId(wo.assignee_ids[0] ?? "");
                        }}
                        className="rounded border border-[var(--border-strong)] px-2 py-1 font-mono text-[10px] hover:border-[var(--accent)] hover:text-[var(--accent)]"
                      >
                        Execute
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
              <h2 className="text-sm font-semibold">Create Work Order</h2>
              <button type="button" onClick={() => setShowCreate(false)}>
                <X className="h-4 w-4 text-[var(--text-muted)]" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3 p-4">
              <select
                value={eqId}
                onChange={(e) => setEqId(e.target.value)}
                className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 text-xs"
              >
                <option value="">Optional equipment...</option>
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
                placeholder="Work order title"
                className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs"
              />
              <textarea
                required
                rows={3}
                value={desc}
                onChange={(e) => setDesc(e.target.value)}
                placeholder="Inspection/repair instructions..."
                className="w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] p-2.5 text-xs"
              />
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value)}
                className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 text-xs"
              >
                <option value="low">low</option>
                <option value="medium">medium</option>
                <option value="high">high</option>
                <option value="critical">critical</option>
              </select>
              <button
                type="submit"
                disabled={createMut.isPending}
                className="h-9 w-full rounded bg-[var(--text-primary)] text-xs font-semibold text-[var(--bg-canvas)]"
              >
                Create Work Order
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
                {active.work_order_code} · {active.status.toUpperCase()}
              </h2>
              <button type="button" onClick={() => setActive(null)}>
                <X className="h-4 w-4 text-[var(--text-muted)]" />
              </button>
            </div>
            <p className="text-xs font-semibold">{active.title}</p>

            {/* Assign Technician */}
            <div className="flex gap-2">
              <select
                value={assigneeId}
                onChange={(e) => setAssigneeId(e.target.value)}
                className="h-8 flex-1 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2 text-xs"
              >
                <option value="">Assign technician...</option>
                {(membersQuery.data ?? []).map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {m.full_name} ({m.role_code})
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={!assigneeId || assignMut.isPending}
                onClick={() => assignMut.mutate({ id: active.id, userId: assigneeId })}
                className="h-8 rounded border border-[var(--accent)]/40 bg-[var(--accent-muted)] px-2.5 font-mono text-[10px] text-[var(--accent)] disabled:opacity-50"
              >
                Assign
              </button>
            </div>

            <textarea
              rows={2}
              value={workNotes}
              onChange={(e) => setWorkNotes(e.target.value)}
              placeholder="Work performed..."
              className="w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] p-2 text-xs"
            />
            <input
              value={actualRoot}
              onChange={(e) => setActualRoot(e.target.value)}
              placeholder="Actual root cause found..."
              className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs"
            />
            <div className="flex flex-wrap gap-2 pt-1">
              {(["in_progress", "completed", "cancelled"] as const).map((next) => (
                <button
                  key={next}
                  type="button"
                  onClick={() =>
                    updateMut.mutate({
                      id: active.id,
                      payload: {
                        status: next,
                        work_performed: workNotes || undefined,
                        actual_root_cause: actualRoot || undefined,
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

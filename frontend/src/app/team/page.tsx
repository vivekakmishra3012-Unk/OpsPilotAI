"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Check, Copy, MailPlus, Shield, Users } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { StatusBadge } from "@/components/status-badge";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  createOrgInvitation,
  fetchAuditLogs,
  fetchOrgMembers,
  updateOrgMember,
} from "@/lib/workspace";

const ROLES = [
  { code: "org_admin", label: "Organization Admin" },
  { code: "maintenance_engineer", label: "Maintenance Engineer" },
  { code: "maintenance_technician", label: "Maintenance Technician" },
  { code: "plant_manager", label: "Plant Manager" },
];

export default function TeamPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<"members" | "audit">("members");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("maintenance_engineer");
  const [inviteToken, setInviteToken] = useState<string | null>(null);
  const [inviteError, setInviteError] = useState<string | null>(null);
  const [memberError, setMemberError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const membersQuery = useQuery({
    queryKey: ["org-members"],
    queryFn: fetchOrgMembers,
    retry: false,
  });

  const auditQuery = useQuery({
    queryKey: ["org-audit-logs"],
    queryFn: () => fetchAuditLogs(50),
    enabled: tab === "audit",
    retry: false,
  });

  const inviteMut = useMutation({
    mutationFn: createOrgInvitation,
    onSuccess: (res) => {
      setInviteEmail("");
      setInviteError(null);
      setInviteToken(res.dev_invite_token ?? null);
      queryClient.invalidateQueries({ queryKey: ["org-audit-logs"] });
    },
    onError: (err) => {
      setInviteError(err instanceof Error ? err.message : "Failed to create invitation.");
    },
  });

  const updateMemberMut = useMutation({
    mutationFn: ({ id, role_code, is_active }: { id: string; role_code?: string; is_active?: boolean }) =>
      updateOrgMember(id, { role_code, is_active }),
    onSuccess: () => {
      setMemberError(null);
      queryClient.invalidateQueries({ queryKey: ["org-members"] });
      queryClient.invalidateQueries({ queryKey: ["org-audit-logs"] });
    },
    onError: (err) => {
      setMemberError(err instanceof Error ? err.message : "Failed to update member.");
    },
  });

  function handleInvite(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setInviteError(null);
    inviteMut.mutate({ email: inviteEmail.trim(), role_code: inviteRole });
  }

  const isAuthRequired =
    membersQuery.isError &&
    membersQuery.error instanceof Error &&
    membersQuery.error.message === "AUTH_REQUIRED";

  return (
    <WorkspaceShell
      title="Team, RBAC & Audit Logs"
      subtitle="Organization members, role assignments, invitations, and security audit trail"
    >
      {isAuthRequired ? (
        <div className="flex flex-col items-center justify-center rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-16 text-center">
          <Users className="h-8 w-8 text-[var(--text-muted)]" />
          <h2 className="mt-3 text-sm font-semibold">Sign in required to manage organization team</h2>
          <p className="mt-1 max-w-md text-xs text-[var(--text-secondary)]">
            Authenticate with an active workspace session to inspect members, send invitations, or
            view audit logs.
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
          <div className="flex gap-1 border-b border-[var(--border-hairline)]">
            <button
              type="button"
              onClick={() => setTab("members")}
              className={`inline-flex items-center gap-1.5 border-b-2 px-3.5 py-2 text-xs font-medium ${
                tab === "members"
                  ? "border-[var(--accent)] text-[var(--accent)]"
                  : "border-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <Users className="h-3.5 w-3.5" />
              Members &amp; Invites
            </button>
            <button
              type="button"
              onClick={() => setTab("audit")}
              className={`inline-flex items-center gap-1.5 border-b-2 px-3.5 py-2 text-xs font-medium ${
                tab === "audit"
                  ? "border-[var(--accent)] text-[var(--accent)]"
                  : "border-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <Shield className="h-3.5 w-3.5" />
              Audit Trail
            </button>
          </div>

          {tab === "members" && (
            <div className="grid gap-4 lg:grid-cols-3">
              <div className="space-y-3 lg:col-span-2">
                {memberError && (
                  <div className="flex items-start gap-2 rounded border border-[var(--err)]/40 bg-[var(--err-muted)] px-3 py-2 text-xs text-[var(--err)]">
                    <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>{memberError}</span>
                  </div>
                )}

                <div className="overflow-hidden rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[var(--border-hairline)] bg-[var(--bg-elevated)] font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                      <tr>
                        <th className="px-4 py-2.5">Member</th>
                        <th className="px-4 py-2.5">Role</th>
                        <th className="px-4 py-2.5">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-hairline)]">
                      {membersQuery.isLoading && (
                        <tr>
                          <td colSpan={3} className="px-4 py-8 text-center font-mono text-[var(--text-muted)]">
                            Loading members...
                          </td>
                        </tr>
                      )}
                      {membersQuery.isError && (
                        <tr>
                          <td colSpan={3} className="px-4 py-8 text-center text-[var(--err)]">
                            {membersQuery.error instanceof Error
                              ? membersQuery.error.message
                              : "Unable to load members."}
                          </td>
                        </tr>
                      )}
                      {membersQuery.data?.map((m) => (
                        <tr key={m.member_id} className="hover:bg-[var(--bg-elevated)]/50">
                          <td className="px-4 py-3">
                            <p className="font-medium text-[var(--text-primary)]">{m.full_name}</p>
                            <p className="font-mono text-[11px] text-[var(--text-muted)]">{m.email}</p>
                          </td>
                          <td className="px-4 py-3">
                            <select
                              value={m.role_code}
                              onChange={(e) =>
                                updateMemberMut.mutate({ id: m.member_id, role_code: e.target.value })
                              }
                              aria-label={`Role for ${m.email}`}
                              className="h-8 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2 font-mono text-[11px] focus:border-[var(--accent)] focus:outline-none"
                            >
                              {ROLES.map((r) => (
                                <option key={r.code} value={r.code}>
                                  {r.label}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td className="px-4 py-3">
                            <StatusBadge
                              status={m.is_active ? "healthy" : "planned"}
                              customLabel={m.is_active ? "ACTIVE" : "INACTIVE"}
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <form
                onSubmit={handleInvite}
                className="space-y-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4"
              >
                <div className="flex items-center gap-2">
                  <MailPlus className="h-4 w-4 text-[var(--accent)]" />
                  <h2 className="text-xs font-semibold">Invite Team Member</h2>
                </div>
                <p className="text-[11px] leading-relaxed text-[var(--text-secondary)]">
                  Requires <code className="font-mono">org_admin</code> role. In non-production
                  environments, the generated single-use invite token is shown below.
                </p>

                {inviteError && (
                  <p className="rounded border border-[var(--err)]/40 bg-[var(--err-muted)] px-2.5 py-1.5 text-[11px] text-[var(--err)]">
                    {inviteError}
                  </p>
                )}

                <input
                  type="email"
                  required
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  placeholder="technician@plant.com"
                  className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 text-xs focus:border-[var(--accent)] focus:outline-none"
                />

                <select
                  value={inviteRole}
                  onChange={(e) => setInviteRole(e.target.value)}
                  aria-label="Invited member role"
                  className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 text-xs focus:border-[var(--accent)] focus:outline-none"
                >
                  {ROLES.map((r) => (
                    <option key={r.code} value={r.code}>
                      {r.label}
                    </option>
                  ))}
                </select>

                <button
                  type="submit"
                  disabled={inviteMut.isPending}
                  className="inline-flex h-9 w-full items-center justify-center rounded bg-[var(--text-primary)] text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90 disabled:opacity-60"
                >
                  {inviteMut.isPending ? "Generating..." : "Create Invitation"}
                </button>

                {inviteToken && (
                  <div className="space-y-1.5 rounded border border-[var(--ok)]/40 bg-[var(--ok-muted)] p-3">
                    <p className="font-mono text-[10px] font-semibold text-[var(--ok)]">
                      DEV INVITE TOKEN GENERATED
                    </p>
                    <div className="flex items-center justify-between gap-2 rounded bg-[var(--bg-canvas)] px-2 py-1.5">
                      <code className="truncate font-mono text-[10px] text-[var(--text-secondary)]">
                        {inviteToken}
                      </code>
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard?.writeText(inviteToken);
                          setCopied(true);
                          setTimeout(() => setCopied(false), 1600);
                        }}
                        aria-label="Copy invite token"
                      >
                        {copied ? (
                          <Check className="h-3.5 w-3.5 text-[var(--ok)]" />
                        ) : (
                          <Copy className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                        )}
                      </button>
                    </div>
                  </div>
                )}
              </form>
            </div>
          )}

          {tab === "audit" && (
            <div className="overflow-hidden rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
              {auditQuery.isError ? (
                <div className="p-6 text-center text-xs text-[var(--err)]">
                  {auditQuery.error instanceof Error
                    ? auditQuery.error.message
                    : "Audit logs require org_admin or plant_manager role."}
                </div>
              ) : (
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[var(--border-hairline)] bg-[var(--bg-elevated)] font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                    <tr>
                      <th className="px-4 py-2.5">Timestamp</th>
                      <th className="px-4 py-2.5">Action</th>
                      <th className="px-4 py-2.5">Entity</th>
                      <th className="hidden px-4 py-2.5 md:table-cell">Request ID</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-hairline)]">
                    {auditQuery.isLoading && (
                      <tr>
                        <td colSpan={4} className="px-4 py-8 text-center font-mono text-[var(--text-muted)]">
                          Loading audit trail...
                        </td>
                      </tr>
                    )}
                    {auditQuery.data?.length === 0 && (
                      <tr>
                        <td colSpan={4} className="px-4 py-8 text-center font-mono text-[var(--text-muted)]">
                          No audit records found.
                        </td>
                      </tr>
                    )}
                    {auditQuery.data?.map((row) => (
                      <tr key={row.id} className="hover:bg-[var(--bg-elevated)]/50">
                        <td className="px-4 py-2.5 font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
                          {new Date(row.created_at).toLocaleString()}
                        </td>
                        <td className="px-4 py-2.5">
                          <span className="rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--accent)]">
                            {row.action}
                          </span>
                        </td>
                        <td className="px-4 py-2.5 font-mono text-[11px] text-[var(--text-secondary)]">
                          {row.entity_type}
                        </td>
                        <td className="hidden px-4 py-2.5 font-mono text-[10px] text-[var(--text-muted)] md:table-cell">
                          {row.request_id ?? "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          )}
        </div>
      )}
    </WorkspaceShell>
  );
}

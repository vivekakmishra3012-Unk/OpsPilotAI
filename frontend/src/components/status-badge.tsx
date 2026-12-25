import type { DependencyStatus } from "@/types/system";

type StatusVariant = DependencyStatus | "ok" | "offline" | "loading" | "completed" | "in_progress" | "planned";

const STYLES: Record<StatusVariant, { bg: string; text: string; dot: string; label: string }> = {
  healthy: {
    bg: "bg-[var(--ok-muted)] border-[var(--ok)]/30",
    text: "text-[var(--ok)]",
    dot: "bg-[var(--ok)] status-dot-live",
    label: "HEALTHY",
  },
  ok: {
    bg: "bg-[var(--ok-muted)] border-[var(--ok)]/30",
    text: "text-[var(--ok)]",
    dot: "bg-[var(--ok)] status-dot-live",
    label: "ONLINE",
  },
  degraded: {
    bg: "bg-[var(--warn-muted)] border-[var(--warn)]/35",
    text: "text-[var(--warn)]",
    dot: "bg-[var(--warn)]",
    label: "DEGRADED",
  },
  unreachable: {
    bg: "bg-[var(--err-muted)] border-[var(--err)]/35",
    text: "text-[var(--err)]",
    dot: "bg-[var(--err)]",
    label: "UNREACHABLE",
  },
  offline: {
    bg: "bg-[var(--err-muted)] border-[var(--err)]/35",
    text: "text-[var(--err)]",
    dot: "bg-[var(--err)]",
    label: "OFFLINE",
  },
  loading: {
    bg: "bg-[var(--bg-subtle)] border-[var(--border-strong)]",
    text: "text-[var(--text-secondary)]",
    dot: "bg-[var(--text-muted)] status-dot-live",
    label: "PROBING",
  },
  completed: {
    bg: "bg-[var(--ok-muted)] border-[var(--ok)]/30",
    text: "text-[var(--ok)]",
    dot: "bg-[var(--ok)]",
    label: "COMPLETE",
  },
  in_progress: {
    bg: "bg-[var(--accent-muted)] border-[var(--accent)]/35",
    text: "text-[var(--accent)]",
    dot: "bg-[var(--accent)] status-dot-live",
    label: "ACTIVE",
  },
  planned: {
    bg: "bg-[var(--bg-subtle)] border-[var(--border-strong)]",
    text: "text-[var(--text-muted)]",
    dot: "bg-[var(--text-muted)]",
    label: "PLANNED",
  },
};

export function StatusBadge({
  status,
  customLabel,
}: {
  status: StatusVariant;
  customLabel?: string;
}) {
  const s = STYLES[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-[10px] font-medium tracking-wider ${s.bg} ${s.text}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot}`} />
      {customLabel ?? s.label}
    </span>
  );
}

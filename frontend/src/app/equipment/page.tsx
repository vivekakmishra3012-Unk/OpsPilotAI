"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { StatusBadge } from "@/components/status-badge";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  createEquipment,
  fetchEquipmentList,
  type EquipmentStatus,
} from "@/lib/equipment";

const STATUS_BADGE_MAP: Record<EquipmentStatus, "healthy" | "degraded" | "unreachable" | "planned"> = {
  healthy: "healthy",
  attention: "degraded",
  critical: "unreachable",
  maintenance: "degraded",
  archived: "planned",
};

const STATUS_FILTERS: Array<{ value: string; label: string }> = [
  { value: "", label: "All Active" },
  { value: "healthy", label: "Healthy" },
  { value: "attention", label: "Attention" },
  { value: "critical", label: "Critical" },
  { value: "maintenance", label: "Maintenance" },
  { value: "archived", label: "Archived" },
];

export default function EquipmentPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [page, setPage] = useState(1);
  const [showCreate, setShowCreate] = useState(false);

  // Create form state
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [category, setCategory] = useState("motor");
  const [manufacturer, setManufacturer] = useState("");
  const [model, setModel] = useState("");
  const [location, setLocation] = useState("");
  const [assetStatus, setAssetStatus] = useState<"healthy" | "attention" | "critical" | "maintenance">("healthy");
  const [params, setParams] = useState<Array<{ key: string; value: string }>>([
    { key: "rated_rpm", value: "" },
  ]);
  const [formError, setFormError] = useState<string | null>(null);

  const listQuery = useQuery({
    queryKey: ["equipment", { search, statusFilter, categoryFilter, page }],
    queryFn: () =>
      fetchEquipmentList({
        q: search,
        status: statusFilter || undefined,
        category: categoryFilter || undefined,
        includeArchived: statusFilter === "archived",
        page,
        pageSize: 20,
      }),
    retry: false,
  });

  const createMutation = useMutation({
    mutationFn: createEquipment,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["equipment"] });
      setShowCreate(false);
      setCode("");
      setName("");
      setManufacturer("");
      setModel("");
      setLocation("");
      setParams([{ key: "rated_rpm", value: "" }]);
      setFormError(null);
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : "Failed to register equipment.");
    },
  });

  function handleCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setFormError(null);
    const operating_parameters: Record<string, string | number> = {};
    for (const row of params) {
      const k = row.key.trim();
      const v = row.value.trim();
      if (!k || !v) continue;
      const numeric = Number(v);
      operating_parameters[k] = Number.isFinite(numeric) ? numeric : v;
    }
    createMutation.mutate({
      equipment_code: code.trim(),
      name: name.trim(),
      category: category.trim(),
      manufacturer: manufacturer.trim() || undefined,
      model: model.trim() || undefined,
      location: location.trim() || undefined,
      status: assetStatus,
      operating_parameters,
    });
  }

  const isAuthRequired =
    listQuery.isError && listQuery.error instanceof Error && listQuery.error.message === "AUTH_REQUIRED";

  return (
    <WorkspaceShell
      title="Equipment Registry"
      subtitle="Tenant-isolated industrial assets, operating specs, and sensor channels"
      actions={
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="inline-flex h-8 items-center gap-1.5 rounded bg-[var(--text-primary)] px-3 text-xs font-semibold text-[var(--bg-canvas)] transition-opacity hover:opacity-90"
        >
          <Plus className="h-3.5 w-3.5" />
          Register Asset
        </button>
      }
    >
      <div className="space-y-4">
        {/* Search & Filter Bar */}
        <div className="flex flex-col gap-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-1 flex-wrap items-center gap-2">
            <div className="relative min-w-[220px] flex-1 max-w-sm">
              <Search className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
              <input
                type="search"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search code, name, location, OEM..."
                className="h-8 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] pl-8 pr-3 text-xs placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
              />
            </div>

            {listQuery.data && listQuery.data.categories.length > 0 && (
              <select
                value={categoryFilter}
                onChange={(e) => {
                  setCategoryFilter(e.target.value);
                  setPage(1);
                }}
                aria-label="Filter by category"
                className="h-8 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 text-xs text-[var(--text-primary)] focus:border-[var(--accent)] focus:outline-none"
              >
                <option value="">All categories</option>
                {listQuery.data.categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-1">
            {STATUS_FILTERS.map((f) => {
              const active = statusFilter === f.value;
              return (
                <button
                  key={f.value}
                  type="button"
                  onClick={() => {
                    setStatusFilter(f.value);
                    setPage(1);
                  }}
                  className={`rounded border px-2.5 py-1 font-mono text-[10px] transition-colors ${
                    active
                      ? "border-[var(--accent)]/40 bg-[var(--accent-muted)] font-semibold text-[var(--accent)]"
                      : "border-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {f.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Auth Required / Error State */}
        {isAuthRequired ? (
          <div className="flex flex-col items-center justify-center rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-16 text-center">
            <Cpu className="h-8 w-8 text-[var(--text-muted)]" />
            <h2 className="mt-3 text-sm font-semibold">Sign in required to load assets</h2>
            <p className="mt-1 max-w-md text-xs text-[var(--text-secondary)]">
              Equipment records are strictly isolated per organization. Sign in with an active
              workspace session to view or register machinery.
            </p>
            <div className="mt-5 flex items-center gap-2.5">
              <Link
                href="/login"
                className="inline-flex h-9 items-center rounded bg-[var(--text-primary)] px-4 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90"
              >
                Sign In
              </Link>
              <Link
                href="/register"
                className="inline-flex h-9 items-center rounded border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-4 text-xs font-medium hover:bg-[var(--bg-subtle)]"
              >
                Create Organization
              </Link>
            </div>
          </div>
        ) : listQuery.isError ? (
          <div className="flex items-start gap-2.5 rounded border border-[var(--err)]/40 bg-[var(--err-muted)] p-4 text-xs text-[var(--err)]">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-semibold">Unable to load equipment registry</p>
              <p className="mt-0.5 text-[var(--text-secondary)]">
                {listQuery.error instanceof Error ? listQuery.error.message : "Unknown error."}
              </p>
            </div>
          </div>
        ) : (
          /* Dense Precision Asset Table */
          <div className="overflow-hidden rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[var(--border-hairline)] bg-[var(--bg-elevated)] font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                  <tr>
                    <th className="px-4 py-2.5">Asset Code</th>
                    <th className="px-4 py-2.5">Name</th>
                    <th className="px-4 py-2.5">Category</th>
                    <th className="hidden px-4 py-2.5 md:table-cell">OEM / Model</th>
                    <th className="hidden px-4 py-2.5 sm:table-cell">Location</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5 text-right">Sensors</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-hairline)]">
                  {listQuery.isLoading && (
                    <tr>
                      <td colSpan={7} className="px-4 py-10 text-center font-mono text-[var(--text-muted)]">
                        Querying organization asset registry...
                      </td>
                    </tr>
                  )}
                  {listQuery.data && listQuery.data.items.length === 0 && (
                    <tr>
                      <td colSpan={7} className="px-4 py-14 text-center">
                        <p className="text-sm font-medium text-[var(--text-primary)]">
                          No equipment matches your filters
                        </p>
                        <p className="mt-1 text-xs text-[var(--text-muted)]">
                          Register your first machine (e.g. M-102 Induction Motor) to start tracking
                          manuals, sensors, and incidents.
                        </p>
                        <button
                          type="button"
                          onClick={() => setShowCreate(true)}
                          className="mt-4 inline-flex h-8 items-center gap-1.5 rounded border border-[var(--accent)]/40 bg-[var(--accent-muted)] px-3 text-xs font-medium text-[var(--accent)] hover:bg-[var(--accent)]/20"
                        >
                          <Plus className="h-3.5 w-3.5" />
                          Register Equipment
                        </button>
                      </td>
                    </tr>
                  )}
                  {listQuery.data?.items.map((item) => (
                    <tr key={item.id} className="transition-colors hover:bg-[var(--bg-elevated)]/65">
                      <td className="px-4 py-3 font-mono font-semibold text-[var(--accent)]">
                        <Link href={`/equipment/${item.id}`} className="hover:underline">
                          {item.equipment_code}
                        </Link>
                      </td>
                      <td className="px-4 py-3 font-medium text-[var(--text-primary)]">
                        <Link href={`/equipment/${item.id}`} className="hover:underline">
                          {item.name}
                        </Link>
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] uppercase text-[var(--text-secondary)]">
                        {item.category}
                      </td>
                      <td className="hidden px-4 py-3 text-[var(--text-secondary)] md:table-cell">
                        {[item.manufacturer, item.model].filter(Boolean).join(" · ") || "—"}
                      </td>
                      <td className="hidden px-4 py-3 text-[var(--text-secondary)] sm:table-cell">
                        {item.location || "—"}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge
                          status={STATUS_BADGE_MAP[item.status]}
                          customLabel={item.status.toUpperCase()}
                        />
                      </td>
                      <td className="px-4 py-3 text-right font-mono tabular-nums text-[var(--text-secondary)]">
                        {item.sensor_count}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {listQuery.data && listQuery.data.total > 0 && (
              <div className="flex items-center justify-between border-t border-[var(--border-hairline)] bg-[var(--bg-elevated)] px-4 py-2 font-mono text-[10px] text-[var(--text-muted)]">
                <span className="tabular-nums">
                  {listQuery.data.total} total asset{listQuery.data.total === 1 ? "" : "s"} · Page{" "}
                  {listQuery.data.page} of {listQuery.data.total_pages}
                </span>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="inline-flex h-7 w-7 items-center justify-center rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] disabled:opacity-40"
                    aria-label="Previous page"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    disabled={page >= listQuery.data.total_pages}
                    onClick={() => setPage((p) => p + 1)}
                    className="inline-flex h-7 w-7 items-center justify-center rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] disabled:opacity-40"
                    aria-label="Next page"
                  >
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Register Equipment Slide-Over Modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-[1px]">
          <div className="flex h-full w-full max-w-lg flex-col border-l border-[var(--border-strong)] bg-[var(--bg-surface)]">
            <div className="flex h-14 items-center justify-between border-b border-[var(--border-hairline)] px-5">
              <div>
                <h2 className="text-sm font-semibold">Register New Equipment</h2>
                <p className="font-mono text-[10px] text-[var(--text-muted)]">
                  Unique asset code scoped to active organization
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowCreate(false)}
                className="rounded p-1 text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
                aria-label="Close modal"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleCreate} className="flex-1 space-y-4 overflow-y-auto p-5">
              {formError && (
                <div className="rounded border border-[var(--err)]/40 bg-[var(--err-muted)] px-3 py-2 text-xs text-[var(--err)]">
                  {formError}
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                    Asset Code *
                  </label>
                  <input
                    required
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    placeholder="M-102"
                    className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 font-mono text-xs uppercase focus:border-[var(--accent)] focus:outline-none"
                  />
                </div>
                <div className="space-y-1">
                  <label className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                    Category *
                  </label>
                  <input
                    required
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    placeholder="motor, pump, cnc"
                    className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs focus:border-[var(--accent)] focus:outline-none"
                  />
                </div>
              </div>

              <div className="space-y-1">
                <label className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                  Equipment Name *
                </label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Primary Conveyor Induction Motor"
                  className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs focus:border-[var(--accent)] focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                    Manufacturer
                  </label>
                  <input
                    value={manufacturer}
                    onChange={(e) => setManufacturer(e.target.value)}
                    placeholder="Siemens"
                    className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs focus:border-[var(--accent)] focus:outline-none"
                  />
                </div>
                <div className="space-y-1">
                  <label className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                    Model
                  </label>
                  <input
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                    placeholder="1LA7-163"
                    className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 font-mono text-xs focus:border-[var(--accent)] focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                    Location / Line
                  </label>
                  <input
                    value={location}
                    onChange={(e) => setLocation(e.target.value)}
                    placeholder="Line B · Bay 4"
                    className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs focus:border-[var(--accent)] focus:outline-none"
                  />
                </div>
                <div className="space-y-1">
                  <label className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                    Initial Status
                  </label>
                  <select
                    value={assetStatus}
                    onChange={(e) =>
                      setAssetStatus(
                        e.target.value as "healthy" | "attention" | "critical" | "maintenance",
                      )
                    }
                    className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 text-xs focus:border-[var(--accent)] focus:outline-none"
                  >
                    <option value="healthy">Healthy</option>
                    <option value="attention">Attention</option>
                    <option value="critical">Critical</option>
                    <option value="maintenance">Maintenance</option>
                  </select>
                </div>
              </div>

              {/* Dynamic Operating Parameters */}
              <div className="space-y-2 border-t border-[var(--border-hairline)] pt-4">
                <div className="flex items-center justify-between">
                  <label className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                    Operating Parameters (JSONB)
                  </label>
                  <button
                    type="button"
                    onClick={() => setParams((p) => [...p, { key: "", value: "" }])}
                    className="font-mono text-[10px] text-[var(--accent)] hover:underline"
                  >
                    + Add spec
                  </button>
                </div>
                {params.map((row, idx) => (
                  <div key={idx} className="flex items-center gap-2">
                    <input
                      value={row.key}
                      onChange={(e) =>
                        setParams((prev) =>
                          prev.map((p, i) => (i === idx ? { ...p, key: e.target.value } : p)),
                        )
                      }
                      placeholder="key (e.g. max_temp_c)"
                      className="h-8 flex-1 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 font-mono text-[11px] focus:border-[var(--accent)] focus:outline-none"
                    />
                    <input
                      value={row.value}
                      onChange={(e) =>
                        setParams((prev) =>
                          prev.map((p, i) => (i === idx ? { ...p, value: e.target.value } : p)),
                        )
                      }
                      placeholder="value (e.g. 85)"
                      className="h-8 flex-1 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 font-mono text-[11px] focus:border-[var(--accent)] focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => setParams((prev) => prev.filter((_, i) => i !== idx))}
                      className="p-1 text-[var(--text-muted)] hover:text-[var(--err)]"
                      aria-label="Remove parameter"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>

              <div className="flex justify-end gap-2 border-t border-[var(--border-hairline)] pt-4">
                <button
                  type="button"
                  onClick={() => setShowCreate(false)}
                  className="h-9 rounded border border-[var(--border-strong)] px-3.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createMutation.isPending}
                  className="h-9 rounded bg-[var(--text-primary)] px-4 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90 disabled:opacity-60"
                >
                  {createMutation.isPending ? "Saving..." : "Register Asset"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </WorkspaceShell>
  );
}

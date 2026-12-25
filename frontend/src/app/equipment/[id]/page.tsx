"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  Archive,
  ArrowLeft,
  Gauge,
  Plus,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { EquipmentRecords } from "@/components/equipment-records";
import { StatusBadge } from "@/components/status-badge";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  addEquipmentSensor,
  archiveEquipment,
  deleteEquipmentSensor,
  fetchEquipmentDetail,
  type EquipmentStatus,
} from "@/lib/equipment";

type ProfileTab = "overview" | "sensors" | "documents" | "incidents" | "work_orders";

const BADGE_FOR: Record<EquipmentStatus, "healthy" | "degraded" | "unreachable" | "planned"> = {
  healthy: "healthy",
  attention: "degraded",
  critical: "unreachable",
  maintenance: "degraded",
  archived: "planned",
};

export default function EquipmentDetailPage() {
  const params = useParams<{ id: string }>();
  const equipmentId = params.id;
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<ProfileTab>("overview");
  const [sensorKey, setSensorKey] = useState("");
  const [sensorName, setSensorName] = useState("");
  const [unit, setUnit] = useState("mm/s");
  const [warnMax, setWarnMax] = useState("");
  const [critMax, setCritMax] = useState("");
  const [sensorError, setSensorError] = useState<string | null>(null);

  const detailQuery = useQuery({
    queryKey: ["equipment-detail", equipmentId],
    queryFn: () => fetchEquipmentDetail(equipmentId),
    enabled: Boolean(equipmentId),
    retry: false,
  });

  const addSensorMut = useMutation({
    mutationFn: (payload: Parameters<typeof addEquipmentSensor>[1]) =>
      addEquipmentSensor(equipmentId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["equipment-detail", equipmentId] });
      queryClient.invalidateQueries({ queryKey: ["equipment"] });
      setSensorKey("");
      setSensorName("");
      setWarnMax("");
      setCritMax("");
      setSensorError(null);
    },
    onError: (err) => {
      setSensorError(err instanceof Error ? err.message : "Failed to add sensor channel.");
    },
  });

  const deleteSensorMut = useMutation({
    mutationFn: (sensorId: string) => deleteEquipmentSensor(equipmentId, sensorId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["equipment-detail", equipmentId] });
      queryClient.invalidateQueries({ queryKey: ["equipment"] });
    },
  });

  const archiveMut = useMutation({
    mutationFn: () => archiveEquipment(equipmentId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["equipment-detail", equipmentId] });
      queryClient.invalidateQueries({ queryKey: ["equipment"] });
    },
  });

  function handleAddSensor(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSensorError(null);
    addSensorMut.mutate({
      sensor_key: sensorKey.trim(),
      display_name: sensorName.trim(),
      unit: unit.trim(),
      warning_max: warnMax.trim() ? Number(warnMax) : null,
      critical_max: critMax.trim() ? Number(critMax) : null,
    });
  }

  const asset = detailQuery.data;

  return (
    <WorkspaceShell
      title={asset ? `${asset.equipment_code} — ${asset.name}` : "Equipment Profile"}
      subtitle={asset ? `${asset.category.toUpperCase()} · ${asset.location ?? "Unassigned location"}` : "Loading asset telemetry..."}
      actions={
        <div className="flex items-center gap-2">
          <Link
            href="/equipment"
            className="inline-flex h-8 items-center gap-1.5 rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] px-2.5 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Registry
          </Link>
          {asset && asset.status !== "archived" && (
            <button
              type="button"
              onClick={() => archiveMut.mutate()}
              disabled={archiveMut.isPending}
              className="inline-flex h-8 items-center gap-1.5 rounded border border-[var(--err)]/35 bg-[var(--err-muted)] px-2.5 text-xs font-medium text-[var(--err)] hover:opacity-90 disabled:opacity-60"
            >
              <Archive className="h-3.5 w-3.5" />
              Archive
            </button>
          )}
        </div>
      }
    >
      {detailQuery.isLoading ? (
        <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-12 text-center font-mono text-xs text-[var(--text-muted)]">
          Loading equipment 360° profile...
        </div>
      ) : detailQuery.isError ? (
        <div className="flex items-start gap-2.5 rounded border border-[var(--err)]/40 bg-[var(--err-muted)] p-4 text-xs text-[var(--err)]">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="font-semibold">Unable to load asset</p>
            <p className="mt-0.5 text-[var(--text-secondary)]">
              {detailQuery.error instanceof Error
                ? detailQuery.error.message === "AUTH_REQUIRED"
                  ? "Sign in required to inspect organization assets."
                  : detailQuery.error.message
                : "Unexpected error."}
            </p>
          </div>
        </div>
      ) : asset ? (
        <div className="space-y-5">
          {/* Header Metric Strip */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
              <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                Asset Status
              </p>
              <div className="mt-2.5">
                <StatusBadge status={BADGE_FOR[asset.status]} customLabel={asset.status.toUpperCase()} />
              </div>
            </div>
            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
              <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                Sensor Channels
              </p>
              <p className="mt-2 font-mono text-xl font-semibold tabular-nums">{asset.sensors.length}</p>
            </div>
            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
              <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                Linked Documents
              </p>
              <p className="mt-2 font-mono text-xl font-semibold tabular-nums">{asset.document_count}</p>
            </div>
            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
              <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                Incidents / Work Orders
              </p>
              <p className="mt-2 font-mono text-xl font-semibold tabular-nums">
                {asset.incident_count} / {asset.work_order_count}
              </p>
            </div>
          </div>

          {/* Profile Tabs */}
          <div className="flex flex-wrap gap-1 border-b border-[var(--border-hairline)]">
            {[
              { id: "overview", label: "Overview & Specs" },
              { id: "sensors", label: `Sensor Channels (${asset.sensors.length})` },
              { id: "documents", label: "Documents" },
              { id: "incidents", label: "Incidents" },
              { id: "work_orders", label: "Work Orders" },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id as ProfileTab)}
                className={`border-b-2 px-3.5 py-2 text-xs font-medium transition-colors ${
                  tab === t.id
                    ? "border-[var(--accent)] text-[var(--accent)]"
                    : "border-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {tab === "overview" && (
            <div className="grid gap-4 lg:grid-cols-2">
              <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5">
                <h2 className="mb-4 font-mono text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  Asset Identification
                </h2>
                <dl className="divide-y divide-[var(--border-hairline)] text-xs">
                  {[
                    ["Equipment Code", asset.equipment_code, true],
                    ["Category", asset.category.toUpperCase(), true],
                    ["Manufacturer", asset.manufacturer ?? "—", false],
                    ["Model", asset.model ?? "—", true],
                    ["Serial Number", asset.serial_number ?? "—", true],
                    ["Location", asset.location ?? "—", false],
                    ["Installation Date", asset.installation_date ?? "—", true],
                    ["Data Origin", asset.data_origin, true],
                  ].map(([k, v, mono]) => (
                    <div key={String(k)} className="flex justify-between gap-4 py-2.5">
                      <dt className="text-[var(--text-muted)]">{k}</dt>
                      <dd className={mono ? "font-mono text-[var(--text-primary)]" : "text-[var(--text-primary)]"}>
                        {v}
                      </dd>
                    </div>
                  ))}
                </dl>
              </section>

              <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5">
                <h2 className="mb-4 font-mono text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  Operating Parameters
                </h2>
                {Object.keys(asset.operating_parameters).length === 0 ? (
                  <p className="text-xs text-[var(--text-muted)]">
                    No operating parameters recorded yet.
                  </p>
                ) : (
                  <dl className="divide-y divide-[var(--border-hairline)] text-xs">
                    {Object.entries(asset.operating_parameters).map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-4 py-2.5">
                        <dt className="font-mono text-[var(--text-secondary)]">{k}</dt>
                        <dd className="font-mono font-semibold tabular-nums text-[var(--text-primary)]">
                          {String(v)}
                        </dd>
                      </div>
                    ))}
                  </dl>
                )}
              </section>
            </div>
          )}

          {tab === "sensors" && (
            <div className="grid gap-4 lg:grid-cols-3">
              <div className="space-y-2.5 lg:col-span-2">
                {asset.sensors.length === 0 ? (
                  <div className="rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] p-10 text-center">
                    <Gauge className="mx-auto h-6 w-6 text-[var(--text-muted)]" />
                    <p className="mt-2 text-xs font-medium">No sensor channels defined</p>
                    <p className="mt-1 text-xs text-[var(--text-muted)]">
                      Register channels like <code className="font-mono">vibration_rms</code> or{" "}
                      <code className="font-mono">bearing_temp_c</code> to validate incoming CSV telemetry.
                    </p>
                  </div>
                ) : (
                  asset.sensors.map((s) => (
                    <div
                      key={s.id}
                      className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4"
                    >
                      <div className="flex items-start justify-between">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-semibold">{s.display_name}</span>
                            <span className="rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--accent)]">
                              {s.sensor_key}
                            </span>
                          </div>
                          <p className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">
                            Unit: {s.unit} · Warn Max: {s.warning_max ?? "—"} · Crit Max:{" "}
                            {s.critical_max ?? "—"}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => deleteSensorMut.mutate(s.id)}
                          aria-label={`Remove ${s.sensor_key}`}
                          className="rounded p-1.5 text-[var(--text-muted)] hover:bg-[var(--err-muted)] hover:text-[var(--err)]"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      {/* Threshold band bar */}
                      <div className="mt-3 grid h-1.5 grid-cols-3 overflow-hidden rounded bg-[var(--bg-subtle)]">
                        <div className="bg-[var(--ok)]/80" />
                        <div className={s.warning_max != null ? "bg-[var(--warn)]/80" : "bg-[var(--bg-subtle)]"} />
                        <div className={s.critical_max != null ? "bg-[var(--err)]/80" : "bg-[var(--bg-subtle)]"} />
                      </div>
                    </div>
                  ))
                )}
              </div>

              <form
                onSubmit={handleAddSensor}
                className="space-y-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4"
              >
                <h3 className="text-xs font-semibold">Add Sensor Channel</h3>
                {sensorError && (
                  <p className="rounded border border-[var(--err)]/40 bg-[var(--err-muted)] px-2.5 py-1.5 text-[11px] text-[var(--err)]">
                    {sensorError}
                  </p>
                )}
                <input
                  required
                  value={sensorKey}
                  onChange={(e) => setSensorKey(e.target.value)}
                  placeholder="sensor_key (e.g. vibration_rms)"
                  className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 font-mono text-xs focus:border-[var(--accent)] focus:outline-none"
                />
                <input
                  required
                  value={sensorName}
                  onChange={(e) => setSensorName(e.target.value)}
                  placeholder="Display name (e.g. Radial Vibration)"
                  className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 text-xs focus:border-[var(--accent)] focus:outline-none"
                />
                <input
                  required
                  value={unit}
                  onChange={(e) => setUnit(e.target.value)}
                  placeholder="Unit (mm/s, C, bar, A)"
                  className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 font-mono text-xs focus:border-[var(--accent)] focus:outline-none"
                />
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="number"
                    step="any"
                    value={warnMax}
                    onChange={(e) => setWarnMax(e.target.value)}
                    placeholder="Warn Max"
                    className="h-9 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 font-mono text-xs focus:border-[var(--accent)] focus:outline-none"
                  />
                  <input
                    type="number"
                    step="any"
                    value={critMax}
                    onChange={(e) => setCritMax(e.target.value)}
                    placeholder="Crit Max"
                    className="h-9 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 font-mono text-xs focus:border-[var(--accent)] focus:outline-none"
                  />
                </div>
                <button
                  type="submit"
                  disabled={addSensorMut.isPending}
                  className="inline-flex h-9 w-full items-center justify-center gap-1.5 rounded bg-[var(--text-primary)] text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90 disabled:opacity-60"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add Channel
                </button>
              </form>
            </div>
          )}

          {(tab === "documents" || tab === "incidents" || tab === "work_orders") && (
            <EquipmentRecords key={tab} kind={tab} equipmentId={equipmentId} />
          )}
        </div>
      ) : null}
    </WorkspaceShell>
  );
}

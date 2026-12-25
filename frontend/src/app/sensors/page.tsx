"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Gauge, Play, Upload } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { StatusBadge } from "@/components/status-badge";
import { WorkspaceShell } from "@/components/workspace-shell";
import { fetchEquipmentList } from "@/lib/equipment";
import {
  fetchSensorDatasets,
  fetchSensorResults,
  fetchSensorSeries,
  reanalyzeDataset,
  uploadSensorDataset,
  type AnomalyMethod,
} from "@/lib/sensors";

export default function SensorsPage() {
  const queryClient = useQueryClient();
  const [selectedDsId, setSelectedDsId] = useState<string | null>(null);
  const [selectedSensor, setSelectedSensor] = useState<string>("");
  const [method, setMethod] = useState<AnomalyMethod>("composite");

  // Upload state
  const [eqId, setEqId] = useState("");
  const [dsName, setDsName] = useState("");
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [uploadErr, setUploadErr] = useState<string | null>(null);

  const datasetsQuery = useQuery({
    queryKey: ["sensor-datasets"],
    queryFn: fetchSensorDatasets,
    retry: false,
  });

  const eqQuery = useQuery({
    queryKey: ["equipment-select-sens"],
    queryFn: () => fetchEquipmentList({ page: 1, pageSize: 50 }),
    retry: false,
  });

  const activeDs =
    datasetsQuery.data?.find((d) => d.id === selectedDsId) ?? datasetsQuery.data?.[0] ?? null;
  const activeSensor =
    selectedSensor && activeDs?.columns_schema.sensors?.includes(selectedSensor)
      ? selectedSensor
      : activeDs?.columns_schema.sensors?.[0] ?? "";

  const resultsQuery = useQuery({
    queryKey: ["sensor-results", activeDs?.id],
    queryFn: () => fetchSensorResults(activeDs!.id),
    enabled: Boolean(activeDs?.id),
    retry: false,
  });

  const seriesQuery = useQuery({
    queryKey: ["sensor-series", activeDs?.id, activeSensor],
    queryFn: () => fetchSensorSeries(activeDs!.id, activeSensor),
    enabled: Boolean(activeDs?.id && activeSensor),
    retry: false,
  });

  const uploadMut = useMutation({
    mutationFn: uploadSensorDataset,
    onSuccess: (created) => {
      setUploadErr(null);
      setDsName("");
      setCsvFile(null);
      setSelectedDsId(created.id);
      setSelectedSensor("");
      queryClient.invalidateQueries({ queryKey: ["sensor-datasets"] });
    },
    onError: (err) => setUploadErr(err instanceof Error ? err.message : "Upload failed."),
  });

  const analyzeMut = useMutation({
    mutationFn: () => reanalyzeDataset(activeDs!.id, method),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["sensor-results", activeDs?.id] });
      queryClient.invalidateQueries({ queryKey: ["sensor-series", activeDs?.id, activeSensor] });
      queryClient.invalidateQueries({ queryKey: ["sensor-datasets"] });
    },
  });

  function handleUpload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!csvFile || !eqId) {
      setUploadErr("Select an equipment asset and a CSV file.");
      return;
    }
    const fd = new FormData();
    fd.append("file", csvFile);
    fd.append("equipment_id", eqId);
    fd.append("name", dsName.trim() || csvFile.name);
    uploadMut.mutate(fd);
  }

  const latestResult = resultsQuery.data?.[0] ?? null;
  const isAuthRequired =
    datasetsQuery.isError &&
    datasetsQuery.error instanceof Error &&
    datasetsQuery.error.message === "AUTH_REQUIRED";

  return (
    <WorkspaceShell
      title="Sensor Data Analytics & Anomaly Detection"
      subtitle="Deterministic Pandas, NumPy & scikit-learn pipeline (zero LLM math)"
    >
      {isAuthRequired ? (
        <div className="flex flex-col items-center justify-center rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-16 text-center">
          <Gauge className="h-8 w-8 text-[var(--text-muted)]" />
          <h2 className="mt-3 text-sm font-semibold">Sign in to analyze sensor datasets</h2>
          <p className="mt-1 max-w-md text-xs text-[var(--text-secondary)]">
            CSV sensor files, statistical summaries, and anomaly scores are strictly isolated per
            organization.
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
          {/* Upload Bar */}
          <form
            onSubmit={handleUpload}
            className="space-y-2.5 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4"
          >
            <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--accent)]">
              Upload Sensor CSV
            </span>
            {uploadErr && (
              <p className="rounded border border-[var(--err)]/40 bg-[var(--err-muted)] px-3 py-1.5 text-xs text-[var(--err)]">
                {uploadErr}
              </p>
            )}
            <div className="flex flex-col gap-2 lg:flex-row">
              <select
                required
                value={eqId}
                onChange={(e) => setEqId(e.target.value)}
                aria-label="Target equipment"
                className="h-9 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 font-mono text-xs lg:w-56"
              >
                <option value="">Select equipment...</option>
                {(eqQuery.data?.items ?? []).map((eq) => (
                  <option key={eq.id} value={eq.id}>
                    {eq.equipment_code} · {eq.name}
                  </option>
                ))}
              </select>
              <input
                value={dsName}
                onChange={(e) => setDsName(e.target.value)}
                placeholder="Dataset label (optional)"
                className="h-9 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs lg:w-56"
              />
              <input
                type="file"
                accept=".csv"
                onChange={(e) => setCsvFile(e.target.files?.[0] ?? null)}
                className="h-9 flex-1 rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2 py-1 text-xs text-[var(--text-secondary)]"
              />
              <button
                type="submit"
                disabled={uploadMut.isPending}
                className="inline-flex h-9 items-center justify-center gap-1.5 rounded bg-[var(--text-primary)] px-4 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90 disabled:opacity-60"
              >
                <Upload className="h-3.5 w-3.5" />
                {uploadMut.isPending ? "Analyzing..." : "Upload & Analyze"}
              </button>
            </div>
          </form>

          {/* Main Grid */}
          {!activeDs ? (
            <div className="rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] p-14 text-center text-xs text-[var(--text-muted)]">
              No sensor CSV datasets uploaded yet. Upload a CSV containing a{" "}
              <code className="font-mono">timestamp</code> column and numeric measurements above.
            </div>
          ) : (
            <div className="grid gap-4 lg:grid-cols-12">
              {/* Dataset List */}
              <aside className="space-y-1.5 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-2.5 lg:col-span-3">
                <p className="px-2 py-1 font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                  Datasets
                </p>
                {datasetsQuery.data?.map((ds) => {
                  const selected = ds.id === activeDs.id;
                  return (
                    <button
                      key={ds.id}
                      type="button"
                      onClick={() => {
                        setSelectedDsId(ds.id);
                        setSelectedSensor("");
                      }}
                      className={`w-full rounded border px-2.5 py-2 text-left text-xs transition-colors ${
                        selected
                          ? "border-[var(--accent)]/40 bg-[var(--accent-muted)]"
                          : "border-transparent hover:bg-[var(--bg-elevated)]"
                      }`}
                    >
                      <p className="truncate font-medium text-[var(--text-primary)]">{ds.name}</p>
                      <p className="mt-0.5 font-mono text-[10px] tabular-nums text-[var(--text-muted)]">
                        {ds.row_count ?? 0} rows · {ds.latest_anomaly_count ?? 0} anomalies
                      </p>
                    </button>
                  );
                })}
              </aside>

              {/* Telemetry Workspace */}
              <section className="space-y-4 lg:col-span-9">
                {/* Controls & Quality Strip */}
                <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      value={activeSensor}
                      onChange={(e) => setSelectedSensor(e.target.value)}
                      aria-label="Select sensor channel"
                      className="h-8 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 font-mono text-xs"
                    >
                      {(activeDs.columns_schema.sensors ?? []).map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                    <select
                      value={method}
                      onChange={(e) => setMethod(e.target.value as AnomalyMethod)}
                      aria-label="Anomaly detection method"
                      className="h-8 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 font-mono text-xs"
                    >
                      <option value="composite">Composite (Z+IQR+IF)</option>
                      <option value="zscore">Z-Score</option>
                      <option value="iqr">IQR</option>
                      <option value="isolation_forest">Isolation Forest</option>
                    </select>
                    <button
                      type="button"
                      disabled={analyzeMut.isPending}
                      onClick={() => analyzeMut.mutate()}
                      className="inline-flex h-8 items-center gap-1 rounded border border-[var(--accent)]/40 bg-[var(--accent-muted)] px-2.5 font-mono text-[11px] font-medium text-[var(--accent)] hover:bg-[var(--accent)]/20"
                    >
                      <Play className="h-3 w-3" />
                      Re-run
                    </button>
                  </div>
                  {latestResult && (
                    <StatusBadge
                      status={latestResult.anomaly_count > 0 ? "degraded" : "healthy"}
                      customLabel={`${latestResult.anomaly_count} ANOMALIES · ${latestResult.execution_ms ?? 0}ms`}
                    />
                  )}
                </div>

                {/* Quality Warnings */}
                {(activeDs.quality_report?.warnings ?? []).length > 0 && (
                  <div className="space-y-1 rounded border border-[var(--warn)]/35 bg-[var(--warn-muted)] px-3.5 py-2.5 text-xs text-[var(--warn)]">
                    {activeDs.quality_report?.warnings?.map((w, i) => (
                      <div key={i} className="flex items-center gap-1.5">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                        <span>{w}</span>
                      </div>
                    ))}
                  </div>
                )}

                {/* Time-Series Chart with Anomaly Markers */}
                <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                  <h2 className="text-sm font-semibold">
                    {activeSensor || "Sensor"} Time-Series &amp; Anomaly Overlay
                  </h2>
                  <p className="mb-3 font-mono text-[10px] text-[var(--text-muted)]">
                    Crimson markers denote statistically flagged anomalous timestamps
                  </p>
                  <div className="h-[250px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={(seriesQuery.data?.points ?? []).map((p) => ({
                          time: new Date(p.timestamp).toLocaleTimeString([], {
                            hour: "2-digit",
                            minute: "2-digit",
                          }),
                          value: p.value,
                          is_anomaly: p.is_anomaly,
                        }))}
                        margin={{ top: 8, right: 16, left: -12, bottom: 4 }}
                      >
                        <CartesianGrid stroke="var(--border-hairline)" strokeDasharray="3 3" vertical={false} />
                        <XAxis
                          dataKey="time"
                          stroke="var(--text-muted)"
                          tick={{ fill: "var(--text-muted)", fontSize: 10, fontFamily: "var(--font-mono)" }}
                        />
                        <YAxis
                          stroke="var(--text-muted)"
                          tick={{ fill: "var(--text-muted)", fontSize: 10, fontFamily: "var(--font-mono)" }}
                        />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "var(--bg-elevated)",
                            borderColor: "var(--border-strong)",
                            fontSize: "11px",
                            fontFamily: "var(--font-mono)",
                          }}
                        />
                        <Line
                          type="monotone"
                          dataKey="value"
                          stroke="var(--accent)"
                          strokeWidth={1.75}
                          isAnimationActive={false}
                          dot={(props) => {
                            const { cx, cy, payload } = props as {
                              cx?: number;
                              cy?: number;
                              payload?: { is_anomaly?: boolean };
                            };
                            if (!payload?.is_anomaly || cx == null || cy == null) return <g key={`d-${cx}-${cy}`} />;
                            return (
                              <circle
                                key={`a-${cx}-${cy}`}
                                cx={cx}
                                cy={cy}
                                r={4.5}
                                fill="var(--err)"
                                stroke="var(--bg-surface)"
                                strokeWidth={1.5}
                              />
                            );
                          }}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {/* Heuristic Fault Indicators */}
                {(latestResult?.fault_predictions ?? []).length > 0 && (
                  <div className="space-y-2 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                    <h3 className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      Heuristic Fault Indicators (Not Verified Failure Labels)
                    </h3>
                    <div className="grid gap-2 sm:grid-cols-2">
                      {latestResult?.fault_predictions?.map((fp, i) => (
                        <div
                          key={i}
                          className="rounded border border-[var(--warn)]/30 bg-[var(--bg-elevated)] p-3 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono font-semibold text-[var(--warn)]">
                              {fp.category}
                            </span>
                            <span className="rounded border border-[var(--border-strong)] px-1.5 py-0.5 font-mono text-[9px] text-[var(--text-muted)]">
                              {fp.label_source}
                            </span>
                          </div>
                          <p className="mt-1 text-[var(--text-secondary)]">{fp.evidence}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Summary Stats Table */}
                {latestResult && (
                  <div className="overflow-hidden rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-[var(--border-hairline)] bg-[var(--bg-elevated)] font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                        <tr>
                          <th className="px-4 py-2">Sensor</th>
                          <th className="px-4 py-2 text-right">Min</th>
                          <th className="px-4 py-2 text-right">Mean</th>
                          <th className="px-4 py-2 text-right">P95</th>
                          <th className="px-4 py-2 text-right">Max</th>
                          <th className="px-4 py-2 text-right">Std</th>
                          <th className="px-4 py-2">Trend</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border-hairline)] font-mono tabular-nums">
                        {Object.entries(latestResult.summary_stats).map(([k, s]) => (
                          <tr key={k}>
                            <td className="px-4 py-2.5 text-[var(--accent)]">{k}</td>
                            <td className="px-4 py-2.5 text-right">{s.min}</td>
                            <td className="px-4 py-2.5 text-right">{s.mean}</td>
                            <td className="px-4 py-2.5 text-right">{s.p95}</td>
                            <td className="px-4 py-2.5 text-right">{s.max}</td>
                            <td className="px-4 py-2.5 text-right">{s.std}</td>
                            <td className="px-4 py-2.5 uppercase text-[10px] text-[var(--text-secondary)]">
                              {s.trend_direction}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </div>
          )}
        </div>
      )}
    </WorkspaceShell>
  );
}

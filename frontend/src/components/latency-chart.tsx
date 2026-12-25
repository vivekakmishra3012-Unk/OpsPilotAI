"use client";

import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { LatencySample } from "@/types/system";

export function LatencyChart({ samples }: { samples: LatencySample[] }) {
  if (samples.length === 0) {
    return (
      <div className="flex h-[240px] flex-col items-center justify-center rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-elevated)]/40 text-center">
        <p className="font-mono text-xs text-[var(--text-secondary)]">
          NO TELEMETRY SAMPLES COLLECTED YET
        </p>
        <p className="mt-1 text-xs text-[var(--text-muted)]">
          Click Refresh or enable auto-poll to record real probe latencies.
        </p>
      </div>
    );
  }

  return (
    <div className="h-[240px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={samples} margin={{ top: 10, right: 16, left: -12, bottom: 4 }}>
          <CartesianGrid stroke="var(--border-hairline)" strokeDasharray="3 3" vertical={false} />
          <XAxis
            dataKey="time"
            stroke="var(--text-muted)"
            tick={{ fill: "var(--text-muted)", fontSize: 10, fontFamily: "var(--font-mono)" }}
            tickLine={false}
          />
          <YAxis
            stroke="var(--text-muted)"
            tick={{ fill: "var(--text-muted)", fontSize: 10, fontFamily: "var(--font-mono)" }}
            tickLine={false}
            unit="ms"
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--border-strong)",
              borderRadius: "4px",
              fontSize: "11px",
              fontFamily: "var(--font-mono)",
              color: "var(--text-primary)",
            }}
          />
          <Legend
            wrapperStyle={{
              fontSize: "11px",
              fontFamily: "var(--font-mono)",
              paddingTop: "8px",
            }}
          />
          <Line
            type="monotone"
            dataKey="api_ms"
            name="API RTT"
            stroke="var(--accent)"
            strokeWidth={2}
            dot={{ r: 2.5 }}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="postgres_ms"
            name="PostgreSQL"
            stroke="var(--ok)"
            strokeWidth={1.75}
            dot={{ r: 2 }}
            connectNulls
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="qdrant_ms"
            name="Qdrant"
            stroke="var(--warn)"
            strokeWidth={1.75}
            dot={{ r: 2 }}
            connectNulls
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="redis_ms"
            name="Redis"
            stroke="#94a3b8"
            strokeWidth={1.5}
            dot={{ r: 2 }}
            connectNulls
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

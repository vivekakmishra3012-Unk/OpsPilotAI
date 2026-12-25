"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { fetchDocuments } from "@/lib/documents";
import { fetchIncidents, fetchWorkOrders } from "@/lib/operations";

export type RecordKind = "documents" | "incidents" | "work_orders";

interface Row {
  id: string;
  title: string;
  meta: string;
}

const LINKS: Record<RecordKind, { href: string; label: string; empty: string }> = {
  documents: { href: "/knowledge", label: "Open Knowledge Base", empty: "No documents linked yet." },
  incidents: { href: "/incidents", label: "Open Incident Center", empty: "No incidents recorded." },
  work_orders: { href: "/work-orders", label: "Open Work Orders", empty: "No work orders yet." },
};

async function loadRows(kind: RecordKind, equipmentId: string): Promise<Row[]> {
  if (kind === "documents") {
    const res = await fetchDocuments({ equipment_id: equipmentId });
    return res.items.map((d) => ({ id: d.id, title: d.title, meta: d.category }));
  }
  const items = kind === "incidents" ? await fetchIncidents() : await fetchWorkOrders();
  return items
    .filter((item) => item.equipment_id === equipmentId)
    .map((item) => ({ id: item.id, title: item.title, meta: item.status.replace(/_/g, " ") }));
}

export function EquipmentRecords({ kind, equipmentId }: { kind: RecordKind; equipmentId: string }) {
  const query = useQuery({
    queryKey: ["equipment-records", kind, equipmentId],
    queryFn: () => loadRows(kind, equipmentId),
  });
  const link = LINKS[kind];

  return (
    <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
      {query.isLoading ? (
        <p className="text-xs text-[var(--text-muted)]">Loading…</p>
      ) : query.isError ? (
        <p className="text-xs text-[var(--err)]">Could not load these records.</p>
      ) : query.data?.length ? (
        <ul className="divide-y divide-[var(--border-hairline)]">
          {query.data.map((row) => (
            <li key={row.id} className="flex items-center justify-between gap-4 py-2.5 text-xs">
              <span>{row.title}</span>
              <span className="font-mono uppercase text-[var(--text-muted)]">{row.meta}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-[var(--text-muted)]">{link.empty}</p>
      )}
      <Link href={link.href} className="mt-3 inline-block text-xs text-[var(--accent)] hover:underline">
        {link.label} →
      </Link>
    </section>
  );
}

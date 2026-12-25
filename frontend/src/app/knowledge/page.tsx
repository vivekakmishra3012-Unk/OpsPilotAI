"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  FileSearch,
  FileText,
  RefreshCw,
  Search,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { StatusBadge } from "@/components/status-badge";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  deleteDocument,
  fetchDocuments,
  formatBytes,
  retryDocument,
  searchDocuments,
  uploadDocument,
  type DocumentCategory,
  type DocumentSearchResponse,
  type IngestionStatus,
} from "@/lib/documents";

const STATUS_MAP: Record<IngestionStatus, "healthy" | "degraded" | "unreachable" | "in_progress" | "planned"> = {
  indexed: "healthy",
  failed: "unreachable",
  uploaded: "planned",
  queued: "in_progress",
  parsing: "in_progress",
  chunking: "in_progress",
  embedding: "in_progress",
};

const CATEGORIES: Array<{ value: DocumentCategory; label: string }> = [
  { value: "manual", label: "Equipment Manual" },
  { value: "sop", label: "Maintenance SOP" },
  { value: "incident_report", label: "Incident Report" },
  { value: "inspection", label: "Inspection Record" },
  { value: "spec_sheet", label: "Spec Sheet" },
  { value: "other", label: "Other" },
];

export default function KnowledgeBasePage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<"library" | "search">("library");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [docSearch, setDocSearch] = useState("");
  const [showUpload, setShowUpload] = useState(false);

  // Upload state
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadCategory, setUploadCategory] = useState<DocumentCategory>("manual");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  // Hybrid RAG search state
  const [ragQuery, setRagQuery] = useState("");
  const [ragMode, setRagMode] = useState<"hybrid" | "dense" | "lexical">("hybrid");
  const [ragResult, setRagResult] = useState<DocumentSearchResponse | null>(null);
  const [ragError, setRagError] = useState<string | null>(null);

  const docsQuery = useQuery({
    queryKey: ["documents", { categoryFilter, docSearch }],
    queryFn: () =>
      fetchDocuments({
        category: categoryFilter || undefined,
        q: docSearch || undefined,
      }),
    retry: false,
  });

  const uploadMut = useMutation({
    mutationFn: uploadDocument,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      setShowUpload(false);
      setUploadTitle("");
      setUploadFile(null);
      setUploadError(null);
    },
    onError: (err) => setUploadError(err instanceof Error ? err.message : "Upload failed."),
  });

  const retryMut = useMutation({
    mutationFn: retryDocument,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["documents"] }),
  });

  const deleteMut = useMutation({
    mutationFn: deleteDocument,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["documents"] }),
  });

  const searchMut = useMutation({
    mutationFn: searchDocuments,
    onSuccess: (res) => {
      setRagResult(res);
      setRagError(null);
    },
    onError: (err) => setRagError(err instanceof Error ? err.message : "Search failed."),
  });

  function handleUpload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!uploadFile) {
      setUploadError("Please select a PDF, DOCX, TXT, CSV, or XLSX file.");
      return;
    }
    setUploadError(null);
    const fd = new FormData();
    fd.append("file", uploadFile);
    fd.append("title", uploadTitle.trim());
    fd.append("category", uploadCategory);
    uploadMut.mutate(fd);
  }

  function handleRagSearch(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (ragQuery.trim().length < 2) return;
    setRagError(null);
    searchMut.mutate({ query: ragQuery.trim(), mode: ragMode, top_k: 6 });
  }

  const isAuthRequired =
    docsQuery.isError && docsQuery.error instanceof Error && docsQuery.error.message === "AUTH_REQUIRED";

  return (
    <WorkspaceShell
      title="Knowledge Base & Hybrid RAG"
      subtitle="Multi-format document ingestion, Qdrant vectors, PostgreSQL FTS, and RRF citations"
      actions={
        <button
          type="button"
          onClick={() => setShowUpload(true)}
          className="inline-flex h-8 items-center gap-1.5 rounded bg-[var(--text-primary)] px-3 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90"
        >
          <Upload className="h-3.5 w-3.5" />
          Upload Document
        </button>
      }
    >
      {isAuthRequired ? (
        <div className="flex flex-col items-center justify-center rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-16 text-center">
          <FileText className="h-8 w-8 text-[var(--text-muted)]" />
          <h2 className="mt-3 text-sm font-semibold">Sign in required to access documents</h2>
          <p className="mt-1 max-w-md text-xs text-[var(--text-secondary)]">
            Uploaded manuals, chunks, and Qdrant vector indexes are strictly isolated per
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
          {/* Tabs */}
          <div className="flex gap-1 border-b border-[var(--border-hairline)]">
            <button
              type="button"
              onClick={() => setTab("library")}
              className={`inline-flex items-center gap-1.5 border-b-2 px-3.5 py-2 text-xs font-medium ${
                tab === "library"
                  ? "border-[var(--accent)] text-[var(--accent)]"
                  : "border-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <FileText className="h-3.5 w-3.5" />
              Document Library
            </button>
            <button
              type="button"
              onClick={() => setTab("search")}
              className={`inline-flex items-center gap-1.5 border-b-2 px-3.5 py-2 text-xs font-medium ${
                tab === "search"
                  ? "border-[var(--accent)] text-[var(--accent)]"
                  : "border-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <FileSearch className="h-3.5 w-3.5" />
              Hybrid RAG Inspector
            </button>
          </div>

          {tab === "library" && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3">
                <div className="relative min-w-[220px] flex-1 max-w-sm">
                  <Search className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
                  <input
                    type="search"
                    value={docSearch}
                    onChange={(e) => setDocSearch(e.target.value)}
                    placeholder="Filter documents by title..."
                    className="h-8 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] pl-8 pr-3 text-xs focus:border-[var(--accent)] focus:outline-none"
                  />
                </div>
                <select
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                  aria-label="Filter category"
                  className="h-8 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 text-xs focus:border-[var(--accent)] focus:outline-none"
                >
                  <option value="">All categories</option>
                  {CATEGORIES.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="overflow-hidden rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[var(--border-hairline)] bg-[var(--bg-elevated)] font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                    <tr>
                      <th className="px-4 py-2.5">Title &amp; File</th>
                      <th className="px-4 py-2.5">Category</th>
                      <th className="px-4 py-2.5">Ingestion</th>
                      <th className="hidden px-4 py-2.5 sm:table-cell text-right">Chunks</th>
                      <th className="hidden px-4 py-2.5 md:table-cell text-right">Size</th>
                      <th className="px-4 py-2.5 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-hairline)]">
                    {docsQuery.isLoading && (
                      <tr>
                        <td colSpan={6} className="px-4 py-10 text-center font-mono text-[var(--text-muted)]">
                          Loading documents...
                        </td>
                      </tr>
                    )}
                    {docsQuery.data?.items.length === 0 && (
                      <tr>
                        <td colSpan={6} className="px-4 py-14 text-center">
                          <p className="text-sm font-medium">No documents uploaded yet</p>
                          <p className="mt-1 text-xs text-[var(--text-muted)]">
                            Upload PDF, DOCX, TXT, CSV, or XLSX manuals to populate hybrid RAG search.
                          </p>
                        </td>
                      </tr>
                    )}
                    {docsQuery.data?.items.map((doc) => {
                      const v = doc.latest_version;
                      return (
                        <tr key={doc.id} className="hover:bg-[var(--bg-elevated)]/55">
                          <td className="px-4 py-3">
                            <p className="font-medium text-[var(--text-primary)]">{doc.title}</p>
                            <p className="font-mono text-[10px] text-[var(--text-muted)]">
                              {v?.file_name ?? "—"} · v{doc.latest_version_number}
                            </p>
                            {v?.error_message && (
                              <p className="mt-1 font-mono text-[10px] text-[var(--err)]">
                                {v.error_message}
                              </p>
                            )}
                          </td>
                          <td className="px-4 py-3 font-mono text-[10px] uppercase text-[var(--text-secondary)]">
                            {doc.category}
                          </td>
                          <td className="px-4 py-3">
                            <StatusBadge
                              status={v ? STATUS_MAP[v.status] : "planned"}
                              customLabel={(v?.status ?? "uploaded").toUpperCase()}
                            />
                          </td>
                          <td className="hidden px-4 py-3 text-right font-mono tabular-nums text-[var(--text-secondary)] sm:table-cell">
                            {v?.chunk_count ?? 0}
                          </td>
                          <td className="hidden px-4 py-3 text-right font-mono tabular-nums text-[var(--text-muted)] md:table-cell">
                            {v ? formatBytes(v.file_size_bytes) : "—"}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <div className="inline-flex items-center gap-1">
                              {v?.status === "failed" && (
                                <button
                                  type="button"
                                  onClick={() => retryMut.mutate(doc.id)}
                                  title="Retry ingestion"
                                  className="rounded p-1.5 text-[var(--warn)] hover:bg-[var(--warn-muted)]"
                                >
                                  <RefreshCw className="h-3.5 w-3.5" />
                                </button>
                              )}
                              <button
                                type="button"
                                onClick={() => deleteMut.mutate(doc.id)}
                                title="Delete document and vectors"
                                className="rounded p-1.5 text-[var(--text-muted)] hover:bg-[var(--err-muted)] hover:text-[var(--err)]"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {tab === "search" && (
            <div className="space-y-4">
              <form
                onSubmit={handleRagSearch}
                className="flex flex-col gap-2 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 sm:flex-row"
              >
                <input
                  value={ragQuery}
                  onChange={(e) => setRagQuery(e.target.value)}
                  placeholder="Ask technical query (e.g. SKF 6310 bearing vibration limit)..."
                  className="h-9 flex-1 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs focus:border-[var(--accent)] focus:outline-none"
                />
                <select
                  value={ragMode}
                  onChange={(e) => setRagMode(e.target.value as "hybrid" | "dense" | "lexical")}
                  aria-label="Retrieval mode"
                  className="h-9 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 font-mono text-xs focus:border-[var(--accent)] focus:outline-none"
                >
                  <option value="hybrid">Hybrid RRF</option>
                  <option value="dense">Dense Vector</option>
                  <option value="lexical">Lexical FTS</option>
                </select>
                <button
                  type="submit"
                  disabled={searchMut.isPending}
                  className="h-9 rounded bg-[var(--text-primary)] px-4 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90 disabled:opacity-60"
                >
                  {searchMut.isPending ? "Searching..." : "Retrieve Evidence"}
                </button>
              </form>

              {ragError && (
                <div className="flex items-start gap-2 rounded border border-[var(--err)]/40 bg-[var(--err-muted)] p-3 text-xs text-[var(--err)]">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{ragError}</span>
                </div>
              )}

              {ragResult && (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[10px] uppercase text-[var(--text-muted)]">
                        Evidence Sufficiency:
                      </span>
                      <StatusBadge
                        status={
                          ragResult.evidence_sufficiency === "sufficient"
                            ? "healthy"
                            : ragResult.evidence_sufficiency === "partial"
                              ? "degraded"
                              : "unreachable"
                        }
                        customLabel={ragResult.evidence_sufficiency.toUpperCase()}
                      />
                    </div>
                    <span className="font-mono text-[10px] text-[var(--text-muted)]">
                      {ragResult.hits.length} citation{ragResult.hits.length === 1 ? "" : "s"} · Mode:{" "}
                      {ragResult.mode}
                    </span>
                  </div>

                  {ragResult.warnings.map((w, idx) => (
                    <div
                      key={idx}
                      className="flex items-center gap-2 rounded border border-[var(--warn)]/40 bg-[var(--warn-muted)] px-3 py-2 text-xs text-[var(--warn)]"
                    >
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      <span>{w}</span>
                    </div>
                  ))}

                  {ragResult.hits.length === 0 ? (
                    <div className="rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] p-10 text-center text-xs text-[var(--text-muted)]">
                      Insufficient evidence found for this query. No chunks matched the tenant-scoped
                      filters.
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      {ragResult.hits.map((hit) => (
                        <article
                          key={hit.chunk_id}
                          className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <span className="rounded border border-[var(--accent)]/40 bg-[var(--accent-muted)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--accent)]">
                                {hit.citation_id}
                              </span>
                              <span className="text-xs font-semibold">{hit.file_name}</span>
                              <span className="font-mono text-[10px] text-[var(--text-muted)]">
                                p.{hit.page_number ?? "n/a"}
                              </span>
                            </div>
                            <div className="flex items-center gap-2 font-mono text-[10px] tabular-nums text-[var(--text-muted)]">
                              <span>RRF {hit.rrf_score.toFixed(4)}</span>
                              {hit.dense_score != null && <span>D {hit.dense_score.toFixed(3)}</span>}
                              {hit.lexical_score != null && <span>L {hit.lexical_score.toFixed(3)}</span>}
                              <span className="uppercase text-[var(--accent)]">
                                {hit.sources.join("+")}
                              </span>
                            </div>
                          </div>
                          <p className="mt-2.5 whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-[var(--text-secondary)]">
                            {hit.excerpt}
                          </p>
                        </article>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Upload Modal */}
      {showUpload && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-[1px]">
          <div className="w-full max-w-md rounded border border-[var(--border-strong)] bg-[var(--bg-surface)]">
            <div className="flex h-12 items-center justify-between border-b border-[var(--border-hairline)] px-4">
              <h2 className="text-sm font-semibold">Upload Technical Document</h2>
              <button
                type="button"
                onClick={() => setShowUpload(false)}
                aria-label="Close upload dialog"
                className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleUpload} className="space-y-3 p-4">
              {uploadError && (
                <p className="rounded border border-[var(--err)]/40 bg-[var(--err-muted)] px-2.5 py-2 text-xs text-[var(--err)]">
                  {uploadError}
                </p>
              )}
              <div className="space-y-1">
                <label className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                  Document Title *
                </label>
                <input
                  required
                  value={uploadTitle}
                  onChange={(e) => setUploadTitle(e.target.value)}
                  placeholder="Pump P-101 Maintenance Manual"
                  className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-xs focus:border-[var(--accent)] focus:outline-none"
                />
              </div>
              <div className="space-y-1">
                <label className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                  Category
                </label>
                <select
                  value={uploadCategory}
                  onChange={(e) => setUploadCategory(e.target.value as DocumentCategory)}
                  className="h-9 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2.5 text-xs focus:border-[var(--accent)] focus:outline-none"
                >
                  {CATEGORIES.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <label className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                  File (PDF, DOCX, TXT, CSV, XLSX · max 25 MB)
                </label>
                <input
                  type="file"
                  accept=".pdf,.docx,.txt,.csv,.xlsx"
                  onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                  className="w-full rounded border border-dashed border-[var(--border-strong)] bg-[var(--bg-canvas)] p-2.5 text-xs text-[var(--text-secondary)] file:mr-3 file:rounded file:border-0 file:bg-[var(--bg-elevated)] file:px-2.5 file:py-1 file:text-xs file:text-[var(--text-primary)]"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowUpload(false)}
                  className="h-9 rounded border border-[var(--border-strong)] px-3 text-xs text-[var(--text-secondary)]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={uploadMut.isPending}
                  className="h-9 rounded bg-[var(--text-primary)] px-4 text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90 disabled:opacity-60"
                >
                  {uploadMut.isPending ? "Ingesting..." : "Upload & Index"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </WorkspaceShell>
  );
}

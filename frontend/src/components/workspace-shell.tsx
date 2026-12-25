"use client";

import {
  Activity,
  AlertTriangle,
  BarChart3,
  ChevronLeft,
  ChevronRight,
  Cpu,
  ExternalLink,
  FileSearch,
  Gauge,
  GitBranch,
  Layers,
  LayoutDashboard,
  MessageSquare,
  Moon,
  ShieldCheck,
  Sun,
  Users,
  Wrench,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { BrandMark } from "@/components/brand-mark";
import { useTheme } from "@/components/providers";
import { API_BASE_URL } from "@/lib/api";

const WORKSPACE_LINKS = [
  { href: "/dashboard", label: "Dashboard", code: "KPI", icon: LayoutDashboard },
  { href: "/equipment", label: "Equipment Registry", code: "EQP", icon: Cpu },
  { href: "/knowledge", label: "Knowledge Base", code: "RAG", icon: FileSearch },
  { href: "/sensors", label: "Sensor Analytics", code: "ML", icon: Gauge },
  { href: "/copilot", label: "AI Copilot", code: "AI", icon: MessageSquare },
  { href: "/investigations", label: "Investigations", code: "LG", icon: GitBranch },
  { href: "/incidents", label: "Incidents", code: "INC", icon: AlertTriangle },
  { href: "/work-orders", label: "Work Orders", code: "WO", icon: Wrench },
  { href: "/evaluations", label: "AI Evals & Cost", code: "EVL", icon: BarChart3 },
  { href: "/team", label: "Team & Audit", code: "IAM", icon: Users },
  { href: "/console", label: "Control Room", code: "SYS", icon: Activity },
];

export function WorkspaceShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const { theme, toggleTheme } = useTheme();
  const [sidebarOpen, setSidebarOpen] = useState(true);

  return (
    <div className="flex min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Left Rail */}
      <aside
        className={`flex shrink-0 flex-col border-r border-[var(--border-hairline)] bg-[var(--bg-surface)] transition-[width] duration-150 ${
          sidebarOpen ? "w-56" : "w-14"
        }`}
      >
        <div className="flex h-14 items-center border-b border-[var(--border-hairline)] px-3">
          <Link href="/" className="flex items-center gap-2.5 overflow-hidden">
            <BrandMark size={24} />
            {sidebarOpen && (
              <div className="truncate">
                <p className="text-xs font-semibold leading-none tracking-tight">OpsPilot AI</p>
                <p className="mt-0.5 font-mono text-[9px] uppercase tracking-wider text-[var(--text-muted)]">
                  Plant Workspace
                </p>
              </div>
            )}
          </Link>
        </div>

        <nav className="flex-1 space-y-1 p-2" aria-label="Workspace navigation">
          {sidebarOpen && (
            <p className="px-2 pb-1 pt-2 font-mono text-[9px] font-medium uppercase tracking-widest text-[var(--text-muted)]">
              Active Modules
            </p>
          )}
          {WORKSPACE_LINKS.map((item) => {
            const Icon = item.icon;
            const active =
              pathname === item.href || (item.href !== "/" && pathname.startsWith(`${item.href}/`));
            return (
              <Link
                key={item.href}
                href={item.href}
                title={!sidebarOpen ? item.label : undefined}
                className={`flex w-full items-center gap-2.5 rounded px-2.5 py-2 text-xs transition-colors ${
                  active
                    ? "border border-[var(--accent)]/30 bg-[var(--accent-muted)] font-medium text-[var(--accent)]"
                    : "border border-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {sidebarOpen && (
                  <>
                    <span className="flex-1 truncate">{item.label}</span>
                    <span className="font-mono text-[9px] opacity-60">{item.code}</span>
                  </>
                )}
              </Link>
            );
          })}

          {sidebarOpen && (
            <div className="mt-6 border-t border-[var(--border-hairline)] pt-4">
              <p className="px-2 pb-2 font-mono text-[9px] font-medium uppercase tracking-widest text-[var(--text-muted)]">
                Workspace &amp; Docs
              </p>
              <Link
                href="/login"
                className="flex items-center gap-2 rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                Sign In / Switch Org
              </Link>
              <a
                href={`${API_BASE_URL}/docs`}
                target="_blank"
                rel="noreferrer"
                className="mt-1 flex items-center justify-between rounded px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <span className="flex items-center gap-2">
                  <Layers className="h-3.5 w-3.5" />
                  Swagger API
                </span>
                <ExternalLink className="h-3 w-3 opacity-60" />
              </a>
            </div>
          )}
        </nav>

        <div className="border-t border-[var(--border-hairline)] p-2">
          <button
            type="button"
            onClick={() => setSidebarOpen((v) => !v)}
            className="flex w-full items-center justify-center gap-1.5 rounded border border-[var(--border-hairline)] py-1.5 font-mono text-[10px] text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
          >
            {sidebarOpen ? (
              <>
                <ChevronLeft className="h-3.5 w-3.5" />
                Collapse
              </>
            ) : (
              <ChevronRight className="h-3.5 w-3.5" />
            )}
          </button>
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-[var(--border-hairline)] bg-[var(--bg-surface)]/95 px-4 backdrop-blur sm:px-6">
          <div className="min-w-0">
            <h1 className="truncate text-sm font-semibold">{title}</h1>
            {subtitle && (
              <p className="hidden truncate font-mono text-[10px] text-[var(--text-muted)] sm:block">
                {subtitle}
              </p>
            )}
          </div>
          <div className="flex items-center gap-2">
            {actions}
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="inline-flex h-8 w-8 items-center justify-center rounded border border-[var(--border-hairline)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}

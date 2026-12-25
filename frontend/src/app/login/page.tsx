"use client";

import { AlertCircle, CheckCircle2, Eye, EyeOff, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { AuthShell } from "@/components/auth-shell";
import { apiLogin, type TokenResponse } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [session, setSession] = useState<TokenResponse | null>(null);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiLogin(email.trim(), password);
      setSession(res);
      const firstOrg = res.user.memberships[0];
      if (firstOrg) {
        window.sessionStorage.setItem("opspilot_org_id", firstOrg.organization_id);
      }
      window.sessionStorage.setItem("opspilot_access_token", res.access_token);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthShell
      title="Sign in to OpsPilot AI"
      subtitle="Authenticate to access your organization's equipment, manuals, and investigations."
    >
      {session ? (
        <div className="space-y-4 rounded border border-[var(--ok)]/40 bg-[var(--ok-muted)] p-5">
          <div className="flex items-center gap-2 text-[var(--ok)]">
            <CheckCircle2 className="h-4 w-4" />
            <span className="text-sm font-semibold">Authenticated</span>
          </div>
          <div className="space-y-1 text-xs text-[var(--text-secondary)]">
            <p>
              Signed in as <strong className="text-[var(--text-primary)]">{session.user.full_name}</strong>{" "}
              (<span className="font-mono">{session.user.email}</span>).
            </p>
            <p className="font-mono text-[11px]">
              Active orgs: {session.user.memberships.length} · Token TTL: {session.expires_in}s
            </p>
          </div>
          <Link
            href="/console"
            className="inline-flex h-9 w-full items-center justify-center rounded bg-[var(--text-primary)] text-xs font-semibold text-[var(--bg-canvas)] hover:opacity-90"
          >
            Enter Control Room
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded border border-[var(--err)]/40 bg-[var(--err-muted)] px-3.5 py-2.5 text-xs text-[var(--err)]"
            >
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="email" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">
              Work Email
            </label>
            <input
              id="email"
              name="email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="engineer@plant.com"
              className="h-10 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="password" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">
              Password
            </label>
            <div className="relative">
              <input
                id="password"
                name="password"
                type={showPassword ? "text" : "password"}
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                className="h-10 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 pr-10 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="inline-flex h-10 w-full items-center justify-center gap-2 rounded bg-[var(--text-primary)] text-xs font-semibold text-[var(--bg-canvas)] transition-opacity hover:opacity-90 disabled:opacity-60"
          >
            {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            {loading ? "Authenticating..." : "Sign In"}
          </button>

          <p className="text-center text-xs text-[var(--text-secondary)]">
            Need a plant workspace?{" "}
            <Link href="/register" className="font-medium text-[var(--accent)] hover:underline">
              Create account &amp; organization
            </Link>
          </p>
        </form>
      )}
    </AuthShell>
  );
}

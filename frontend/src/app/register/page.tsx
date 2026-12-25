"use client";

import { AlertCircle, CheckCircle2, Eye, EyeOff, Loader2 } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { AuthShell } from "@/components/auth-shell";
import { apiRegister, type TokenResponse } from "@/lib/auth";

function passwordScore(pw: string): number {
  let score = 0;
  if (pw.length >= 10) score += 1;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) score += 1;
  if (/\d/.test(pw)) score += 1;
  if (/[^A-Za-z0-9]/.test(pw)) score += 1;
  return score;
}

export default function RegisterPage() {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [orgName, setOrgName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [session, setSession] = useState<TokenResponse | null>(null);

  const score = passwordScore(password);
  const scoreLabels = ["Weak", "Fair", "Good", "Strong", "Excellent"];
  const scoreColors = ["var(--err)", "var(--warn)", "var(--warn)", "var(--ok)", "var(--ok)"];

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    if (password.length < 10) {
      setError("Password must be at least 10 characters.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiRegister({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        organization_name: orgName.trim() || undefined,
      });
      setSession(res);
      const firstOrg = res.user.memberships[0];
      if (firstOrg) {
        window.sessionStorage.setItem("opspilot_org_id", firstOrg.organization_id);
      }
      window.sessionStorage.setItem("opspilot_access_token", res.access_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthShell
      title="Create your OpsPilot workspace"
      subtitle="Register as an Organization Administrator and provision an isolated tenant."
    >
      {session ? (
        <div className="space-y-4 rounded border border-[var(--ok)]/40 bg-[var(--ok-muted)] p-5">
          <div className="flex items-center gap-2 text-[var(--ok)]">
            <CheckCircle2 className="h-4 w-4" />
            <span className="text-sm font-semibold">Workspace Provisioned</span>
          </div>
          <div className="space-y-1 text-xs text-[var(--text-secondary)]">
            <p>
              Welcome, <strong className="text-[var(--text-primary)]">{session.user.full_name}</strong>.
            </p>
            {session.user.memberships[0] && (
              <p className="font-mono text-[11px]">
                Org: {session.user.memberships[0].organization_name} · Role:{" "}
                {session.user.memberships[0].role_code}
              </p>
            )}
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
            <label htmlFor="full_name" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">
              Full Name
            </label>
            <input
              id="full_name"
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Aarav Mehta"
              className="h-10 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="reg_email" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">
              Work Email
            </label>
            <input
              id="reg_email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="admin@company.com"
              className="h-10 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="org_name" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">
              Organization / Plant Name
            </label>
            <input
              id="org_name"
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
              placeholder="Apex Precision Plant (optional)"
              className="h-10 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="reg_password" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">
              Password (min 10 chars)
            </label>
            <div className="relative">
              <input
                id="reg_password"
                type={showPassword ? "text" : "password"}
                required
                minLength={10}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Create a strong password"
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
            {password.length > 0 && (
              <div className="space-y-1 pt-1">
                <div className="grid grid-cols-4 gap-1">
                  {[0, 1, 2, 3].map((i) => (
                    <div
                      key={i}
                      className="h-1 rounded-sm transition-colors"
                      style={{
                        backgroundColor: i < score ? scoreColors[score] : "var(--bg-subtle)",
                      }}
                    />
                  ))}
                </div>
                <p className="font-mono text-[10px]" style={{ color: scoreColors[score] }}>
                  Strength: {scoreLabels[score]}
                </p>
              </div>
            )}
          </div>

          <button
            type="submit"
            disabled={loading}
            className="inline-flex h-10 w-full items-center justify-center gap-2 rounded bg-[var(--text-primary)] text-xs font-semibold text-[var(--bg-canvas)] transition-opacity hover:opacity-90 disabled:opacity-60"
          >
            {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            {loading ? "Provisioning..." : "Create Account"}
          </button>

          <p className="text-center text-xs text-[var(--text-secondary)]">
            Already registered?{" "}
            <Link href="/login" className="font-medium text-[var(--accent)] hover:underline">
              Sign in
            </Link>
          </p>
        </form>
      )}
    </AuthShell>
  );
}

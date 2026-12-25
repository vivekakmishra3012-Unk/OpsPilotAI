export function BrandMark({ size = 26 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect
        x="1.5"
        y="1.5"
        width="29"
        height="29"
        rx="6"
        stroke="currentColor"
        strokeWidth="1.5"
        className="text-[var(--border-strong)]"
      />
      <path
        d="M16 6L24.66 11V21L16 26L7.34 21V11L16 6Z"
        stroke="currentColor"
        strokeWidth="1.75"
        className="text-[var(--accent)]"
      />
      <circle cx="16" cy="16" r="3" fill="currentColor" className="text-[var(--text-primary)]" />
      <path
        d="M16 6V10M16 22V26M7.34 11L10.8 13M21.2 19L24.66 21M24.66 11L21.2 13M10.8 19L7.34 21"
        stroke="currentColor"
        strokeWidth="1.25"
        className="text-[var(--text-muted)]"
      />
    </svg>
  );
}

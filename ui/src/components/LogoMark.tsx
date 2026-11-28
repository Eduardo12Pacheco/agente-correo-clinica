export interface LogoMarkProps {
  size?: number;
  className?: string;
}

/**
 * Canonical suite ceibo leaf (DESIGN §9): the paths of
 * `agente-llamadas-clinica/ui/src/components/Logo.tsx` copied verbatim.
 * The leaf uses `currentColor` and the veins `--accent-fg` so it stays
 * legible in light and dark themes.
 */
export function LogoMark({ size = 28, className }: LogoMarkProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden
      focusable="false"
    >
      <path
        d="M16 3c5 5 10 7 10 13 0 6-4.7 10-10 13C11.7 26 7 22 7 16 7 10 11 8 16 3Z"
        fill="currentColor"
      />
      <path
        d="M16 7v15M16 13l5-3M16 17l-5-3"
        stroke="var(--accent-fg)"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

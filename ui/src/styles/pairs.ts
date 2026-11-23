/**
 * Every text/background token pair used by components (DESIGN §2).
 * The contrast unit test resolves these names from tokens.css.
 */
export interface TokenPair {
  label: string;
  fg: string;
  bg: string;
  min: number;
}

export const pairs: TokenPair[] = [
  { label: "text/bg", fg: "--text", bg: "--bg", min: 4.5 },
  { label: "text/surface", fg: "--text", bg: "--surface", min: 4.5 },
  { label: "text/surface-2", fg: "--text", bg: "--surface-2", min: 4.5 },
  { label: "text-muted/bg", fg: "--text-muted", bg: "--bg", min: 4.5 },
  { label: "text-muted/surface", fg: "--text-muted", bg: "--surface", min: 4.5 },
  { label: "text-muted/surface-2", fg: "--text-muted", bg: "--surface-2", min: 4.5 },
  { label: "text-subtle/bg", fg: "--text-subtle", bg: "--bg", min: 4.5 },
  { label: "text-subtle/surface", fg: "--text-subtle", bg: "--surface", min: 4.5 },
  { label: "accent/bg", fg: "--accent", bg: "--bg", min: 4.5 },
  { label: "accent/surface", fg: "--accent", bg: "--surface", min: 4.5 },
  { label: "accent/surface-2", fg: "--accent", bg: "--surface-2", min: 4.5 },
  { label: "accent/accent-soft", fg: "--accent", bg: "--accent-soft", min: 4.5 },
  { label: "accent-fg/accent", fg: "--accent-fg", bg: "--accent", min: 4.5 },
  { label: "success-fg/success-soft", fg: "--success-fg", bg: "--success-soft", min: 4.5 },
  { label: "warning-fg/warning-soft", fg: "--warning-fg", bg: "--warning-soft", min: 4.5 },
  { label: "danger-fg/danger-soft", fg: "--danger-fg", bg: "--danger-soft", min: 4.5 },
  { label: "info-fg/info-soft", fg: "--info-fg", bg: "--info-soft", min: 4.5 },
  { label: "danger/surface", fg: "--danger", bg: "--surface", min: 4.5 },
  { label: "success/surface", fg: "--success", bg: "--surface", min: 4.5 },
  { label: "border/surface", fg: "--border", bg: "--surface", min: 1.1 },
];

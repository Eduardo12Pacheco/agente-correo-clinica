import type { ButtonHTMLAttributes, ReactNode } from "react";

import { cn } from "@/components/cn";
import { Tooltip } from "@/components/Tooltip";

export interface IconButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "children"> {
  icon: ReactNode;
  label: string;
  variant?: "primary" | "secondary" | "ghost" | "danger";
  tooltipSide?: "top" | "right" | "bottom" | "left";
}

const VARIANTS = {
  primary: "bg-accent text-accent-fg hover:brightness-110",
  secondary: "bg-surface text-text border border-border hover:bg-surface-2",
  ghost: "bg-transparent text-text-muted hover:bg-surface-2 hover:text-text",
  danger: "bg-danger text-white hover:brightness-110",
} as const;

export function IconButton({
  icon,
  label,
  variant = "ghost",
  tooltipSide = "top",
  className,
  type = "button",
  ...rest
}: IconButtonProps) {
  return (
    <Tooltip content={label} side={tooltipSide}>
      <button
        type={type}
        aria-label={label}
        className={cn(
          "inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[6px] transition-colors",
          "focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
          "disabled:pointer-events-none disabled:opacity-50",
          VARIANTS[variant],
          className,
        )}
        {...rest}
      >
        {icon}
      </button>
    </Tooltip>
  );
}

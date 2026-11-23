import { cn } from "@/components/cn";

export interface AvatarProps {
  name?: string | null;
  size?: 24 | 32 | 40;
  unknown?: boolean;
  className?: string;
}

function initials(name?: string | null): string {
  if (!name) {
    return "?";
  }
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) {
    return "?";
  }
  const first = words[0]?.[0] ?? "";
  const last = words.length > 1 ? (words[words.length - 1]?.[0] ?? "") : "";
  return `${first}${last}`.toUpperCase();
}

export function Avatar({ name, size = 32, unknown = false, className }: AvatarProps) {
  const text = unknown ? "?" : initials(name);
  return (
    <span
      aria-hidden
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full bg-accent-soft text-caption font-medium text-accent",
        size === 24 && "h-6 w-6 text-[10px]",
        size === 32 && "h-8 w-8",
        size === 40 && "h-10 w-10 text-small",
        className,
      )}
    >
      {text}
    </span>
  );
}

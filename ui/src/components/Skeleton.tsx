import { cn } from "@/components/cn";

export interface SkeletonProps {
  className?: string;
  lines?: number;
}

export function Skeleton({ className, lines = 1 }: SkeletonProps) {
  return (
    <div className="flex w-full flex-col gap-2" aria-hidden data-testid="skeleton">
      {Array.from({ length: lines }).map((_, index) => (
        <div
          key={index}
          className={cn("h-4 animate-pulse rounded-[4px] bg-surface-2", className)}
        />
      ))}
    </div>
  );
}

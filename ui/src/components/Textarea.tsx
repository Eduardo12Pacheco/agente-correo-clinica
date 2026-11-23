import { forwardRef, useId } from "react";
import type { TextareaHTMLAttributes } from "react";

import { cn } from "@/components/cn";

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  helper?: string;
  error?: string;
}

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(function Textarea(
  { className, label, helper, error, id, rows = 4, ...rest },
  ref,
) {
  const generated = useId();
  const textareaId = id ?? generated;
  const describedBy = error ? `${textareaId}-error` : helper ? `${textareaId}-helper` : undefined;
  return (
    <div className="flex w-full flex-col gap-1.5">
      {label ? (
        <label htmlFor={textareaId} className="text-small text-text-muted">
          {label}
        </label>
      ) : null}
      <textarea
        ref={ref}
        id={textareaId}
        rows={rows}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={cn(
          "w-full resize-y rounded-[6px] border border-border bg-surface px-3 py-2 text-small text-text",
          "placeholder:text-text-subtle focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
          "disabled:cursor-not-allowed disabled:opacity-60",
          error && "border-danger",
          className,
        )}
        {...rest}
      />
      {error ? (
        <p id={`${textareaId}-error`} className="text-caption text-danger">
          {error}
        </p>
      ) : helper ? (
        <p id={`${textareaId}-helper`} className="text-caption text-text-muted">
          {helper}
        </p>
      ) : null}
    </div>
  );
});

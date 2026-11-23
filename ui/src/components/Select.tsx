import * as SelectPrimitive from "@radix-ui/react-select";
import { Check, ChevronDown } from "lucide-react";
import { useId } from "react";

import { cn } from "@/components/cn";

export interface SelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

export interface SelectProps {
  label?: string;
  value?: string;
  onValueChange: (value: string) => void;
  items: SelectOption[];
  placeholder?: string;
  helper?: string;
  error?: string;
  disabled?: boolean;
  className?: string;
}

export function Select({
  label,
  value,
  onValueChange,
  items,
  placeholder,
  helper,
  error,
  disabled,
  className,
}: SelectProps) {
  const generated = useId();
  const selectId = `select-${generated}`;
  return (
    <div className="flex w-full flex-col gap-1.5">
      {label ? (
        <label htmlFor={selectId} className="text-small text-text-muted">
          {label}
        </label>
      ) : null}
      <SelectPrimitive.Root value={value} onValueChange={onValueChange} disabled={disabled}>
        <SelectPrimitive.Trigger
          id={selectId}
          aria-label={label}
          aria-invalid={error ? true : undefined}
          className={cn(
            "flex h-9 w-full items-center justify-between gap-2 rounded-[6px] border border-border bg-surface px-3 text-left text-small text-text",
            "focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
            "disabled:cursor-not-allowed disabled:opacity-60",
            error && "border-danger",
            className,
          )}
        >
          <SelectPrimitive.Value placeholder={placeholder} />
          <SelectPrimitive.Icon>
            <ChevronDown size={16} strokeWidth={1.5} aria-hidden />
          </SelectPrimitive.Icon>
        </SelectPrimitive.Trigger>
        <SelectPrimitive.Portal>
          <SelectPrimitive.Content
            position="popper"
            sideOffset={4}
            className="z-50 min-w-[var(--radix-select-trigger-width)] overflow-hidden rounded-[6px] border border-border bg-surface shadow-[var(--shadow-2)]"
          >
            <SelectPrimitive.Viewport className="p-1">
              {items.map((item) => (
                <SelectPrimitive.Item
                  key={item.value}
                  value={item.value}
                  disabled={item.disabled}
                  className={cn(
                    "flex cursor-pointer select-none items-center justify-between rounded-[4px] px-2 py-1.5 text-small text-text outline-none",
                    "data-[highlighted]:bg-surface-2 data-[disabled]:pointer-events-none data-[disabled]:opacity-50",
                  )}
                >
                  <SelectPrimitive.ItemText>{item.label}</SelectPrimitive.ItemText>
                  <SelectPrimitive.ItemIndicator>
                    <Check size={14} strokeWidth={1.5} aria-hidden />
                  </SelectPrimitive.ItemIndicator>
                </SelectPrimitive.Item>
              ))}
            </SelectPrimitive.Viewport>
          </SelectPrimitive.Content>
        </SelectPrimitive.Portal>
      </SelectPrimitive.Root>
      {error ? (
        <p className="text-caption text-danger">{error}</p>
      ) : helper ? (
        <p className="text-caption text-text-muted">{helper}</p>
      ) : null}
    </div>
  );
}

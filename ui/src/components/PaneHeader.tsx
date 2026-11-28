import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { ArrowLeft, MoreHorizontal } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/components/cn";
import { Button } from "@/components/Button";
import { IconButton } from "@/components/IconButton";
import { Tooltip } from "@/components/Tooltip";
import { useT } from "@/i18n/useT";

export interface PaneAction {
  key: string;
  label: string;
  onClick: () => void;
  variant?: "primary" | "secondary" | "ghost";
  icon?: ReactNode;
  disabled?: boolean;
  tooltip?: string;
}

export interface PaneHeaderProps {
  title: string;
  subtitle?: ReactNode;
  backLabel?: string;
  onBack?: () => void;
  actions?: PaneAction[];
  /** At most two visible actions (DESIGN §6); narrower panes may show fewer. */
  maxVisible?: number;
  className?: string;
}

export function PaneHeader({
  title,
  subtitle,
  backLabel,
  onBack,
  actions = [],
  maxVisible = 2,
  className,
}: PaneHeaderProps) {
  const t = useT();
  const limit = Math.min(2, Math.max(1, maxVisible));
  const visible = actions.length > limit ? actions.slice(0, limit) : actions;
  const overflow = actions.length > limit ? actions.slice(limit) : [];

  return (
    <header
      className={cn(
        "flex h-14 shrink-0 items-center justify-between gap-3 border-b border-border px-4",
        className,
      )}
    >
      <div className="flex min-w-0 flex-1 items-center gap-2">
        {onBack ? (
          <IconButton
            icon={<ArrowLeft size={16} strokeWidth={1.5} />}
            label={backLabel ?? t("common.back")}
            onClick={onBack}
          />
        ) : null}
        <div className="flex min-w-0 flex-1 flex-col justify-center gap-0.5">
          <h2
            data-testid="pane-title"
            className="truncate text-h3 text-text"
            title={title}
          >
            {title}
          </h2>
          {subtitle ? (
            <div className="flex min-w-0 items-center gap-2 overflow-hidden text-caption text-text-muted">
              {subtitle}
            </div>
          ) : null}
        </div>
      </div>
      {actions.length > 0 ? (
        <div className="flex shrink-0 items-center gap-2">
          {visible.map((action) => {
            const button = (
              <Button
                key={action.key}
                size="sm"
                variant={action.variant ?? "secondary"}
                onClick={action.onClick}
                leadingIcon={action.icon}
                disabled={action.disabled}
              >
                {action.label}
              </Button>
            );
            return action.tooltip ? (
              <Tooltip key={action.key} content={action.tooltip}>
                <span className="inline-flex" title={action.tooltip}>
                  {button}
                </span>
              </Tooltip>
            ) : (
              button
            );
          })}
          {overflow.length > 0 ? (
            <DropdownMenu.Root>
              <DropdownMenu.Trigger asChild>
                <button
                  type="button"
                  aria-label={t("common.moreActions")}
                  title={t("common.moreActions")}
                  className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[6px] text-text-muted transition-colors hover:bg-surface-2 hover:text-text focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
                >
                  <MoreHorizontal size={16} strokeWidth={1.5} aria-hidden />
                </button>
              </DropdownMenu.Trigger>
              <DropdownMenu.Portal>
                <DropdownMenu.Content
                  align="end"
                  sideOffset={6}
                  className="z-50 min-w-[180px] rounded-[6px] border border-border bg-surface p-1 shadow-[var(--shadow-2)]"
                >
                  {overflow.map((action) => (
                    <DropdownMenu.Item
                      key={action.key}
                      onSelect={action.onClick}
                      className="cursor-pointer rounded-[4px] px-2 py-1.5 text-small text-text outline-none data-[highlighted]:bg-surface-2"
                    >
                      {action.label}
                    </DropdownMenu.Item>
                  ))}
                </DropdownMenu.Content>
              </DropdownMenu.Portal>
            </DropdownMenu.Root>
          ) : null}
        </div>
      ) : null}
    </header>
  );
}

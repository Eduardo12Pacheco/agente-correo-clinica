import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { ChevronDown, LogOut, Moon, Search, Sun } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";

import { logout } from "@/api/client";
import { queryKeys, useMe, useStatus } from "@/api/queries";
import { Badge } from "@/components/Badge";
import { IconButton } from "@/components/IconButton";
import { cn } from "@/components/cn";
import { LogoMark } from "@/components/LogoMark";
import { useTheme } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import type { TranslationKey } from "@/i18n/useT";
import { useQueryClient } from "@tanstack/react-query";

function modelLabel(
  t: (key: TranslationKey, params?: Record<string, string | number>) => string,
  status: ReturnType<typeof useStatus>["data"],
): string {
  if (!status) {
    return t("shell.modelDown");
  }
  if (!status.model.ok) {
    return t("shell.modelDown");
  }
  if (status.model.provider === "fake") {
    return t("shell.modelFake");
  }
  return t("shell.modelOk", { model: status.model.model });
}

function isMac(): boolean {
  return typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
}

export function TopBar({ onOpenPalette }: { onOpenPalette: () => void }) {
  const t = useT();
  const { theme, toggle } = useTheme();
  const { data: me } = useMe();
  const { data: status } = useStatus();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const ok = status?.model.ok ?? false;
  const pillLabel = modelLabel(t, status);
  const roleKey = (me?.role ?? "recepcion") as "recepcion" | "clinician" | "admin";

  async function handleLogout() {
    try {
      await logout();
    } finally {
      queryClient.removeQueries({ queryKey: queryKeys.me });
      queryClient.clear();
      navigate("/login", { replace: true });
    }
  }

  return (
    <header
      data-testid="app-topbar"
      className="relative flex h-14 w-full shrink-0 items-center border-b border-border bg-surface px-4"
    >
      <div className="flex min-w-0 items-center gap-2.5">
        <LogoMark size={28} className="shrink-0 text-accent" />
        <span className="whitespace-nowrap text-[15px] font-semibold leading-[22px] text-text">
          {t("common.clinicName")}
        </span>
        <span className="hidden whitespace-nowrap text-[14px] leading-[22px] text-text-muted sm:inline">
          {t("shell.productName")}
        </span>
      </div>

      <button
        type="button"
        onClick={onOpenPalette}
        aria-label={t("shell.searchPlaceholder")}
        style={{ width: "min(420px, 36vw)" }}
        className="absolute left-1/2 top-1/2 flex h-9 -translate-x-1/2 -translate-y-1/2 items-center gap-2 rounded-[6px] border border-border bg-surface-2 px-3 text-small text-text-subtle transition-[border-color] hover:border-accent/40"
      >
        <Search size={16} strokeWidth={1.5} aria-hidden />
        <span className="flex-1 text-left">{t("shell.searchPlaceholder")}</span>
        <kbd className="shrink-0 rounded border border-border bg-surface px-1 font-mono text-[11px] leading-4 text-text-subtle">
          {isMac() ? "⌘K" : t("shell.searchShortcut")}
        </kbd>
      </button>

      <div className="ml-auto flex shrink-0 items-center gap-2">
        <Link
          to="/ajustes"
          className={cn(
            "inline-flex h-6 items-center gap-2 rounded-[999px] px-2.5 text-caption",
            ok ? "bg-success-soft text-success-fg" : "bg-danger-soft text-danger-fg",
          )}
          aria-label={pillLabel}
          title={status?.model.detail || pillLabel}
        >
          <span
            aria-hidden
            data-testid="model-dot"
            className={cn("h-2 w-2 rounded-full", ok ? "bg-success" : "bg-danger")}
          />
          {pillLabel}
        </Link>
        {status?.demo ? <Badge variant="accent">{t("common.demo")}</Badge> : null}
        <IconButton
          icon={
            theme === "dark" ? (
              <Sun size={18} strokeWidth={1.5} />
            ) : (
              <Moon size={18} strokeWidth={1.5} />
            )
          }
          label={theme === "dark" ? t("shell.themeLight") : t("shell.themeDark")}
          onClick={toggle}
        />
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild>
            <button
              type="button"
              className="inline-flex h-9 items-center gap-2 rounded-[6px] px-1.5 text-[14px] leading-[22px] text-text hover:bg-surface-2 focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
              aria-label={t("shell.userMenu")}
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-accent-soft text-caption font-medium text-accent">
                {(me?.username ?? "?").slice(0, 1).toUpperCase()}
              </span>
              <span className="hidden max-w-[120px] truncate lg:inline">{me?.username}</span>
              <ChevronDown size={16} strokeWidth={1.5} aria-hidden />
            </button>
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content
              align="end"
              sideOffset={6}
              className="z-50 min-w-[200px] rounded-[6px] border border-border bg-surface p-1 shadow-[var(--shadow-2)]"
            >
              <div className="px-2 py-1.5">
                <p className="text-small text-text">{me?.username}</p>
                <p className="text-caption text-text-muted">{t(`roles.${roleKey}`)}</p>
              </div>
              <DropdownMenu.Separator className="my-1 h-px bg-border" />
              <DropdownMenu.Item
                onSelect={() => {
                  void handleLogout();
                }}
                className="flex cursor-pointer items-center gap-2 rounded-[4px] px-2 py-1.5 text-small text-text outline-none data-[highlighted]:bg-surface-2"
              >
                <LogOut size={14} strokeWidth={1.5} aria-hidden />
                {t("shell.logout")}
              </DropdownMenu.Item>
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      </div>
    </header>
  );
}

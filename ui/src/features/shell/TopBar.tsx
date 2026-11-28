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
    <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-border bg-surface px-4">
      <div className="flex min-w-0 items-center gap-2">
        <LogoMark className="text-accent" />
        <span className="text-h3 text-text">{t("common.clinicName")}</span>
        <span className="text-small text-text-muted">{t("shell.productName")}</span>
      </div>

      <div className="flex flex-1 items-center justify-center">
        <button
          type="button"
          onClick={onOpenPalette}
          aria-label={t("shell.searchPlaceholder")}
          className="flex h-9 w-full max-w-[360px] items-center gap-2 rounded-[6px] border border-border bg-surface-2 px-3 text-small text-text-muted transition-[border-color] hover:border-accent/40"
        >
          <Search size={16} strokeWidth={1.5} aria-hidden />
          <span className="flex-1 text-left">{t("shell.searchPlaceholder")}</span>
          <kbd className="rounded border border-border bg-surface px-1 text-caption text-text-subtle">
            {t("shell.searchShortcut")}
          </kbd>
        </button>
      </div>

      <div className="flex shrink-0 items-center gap-2">
        <Link
          to="/ajustes"
          className={cn(
            "inline-flex h-6 items-center gap-2 rounded-[999px] border border-border px-2 text-caption",
            ok ? "text-text-muted" : "bg-danger-soft text-danger-fg",
          )}
          aria-label={pillLabel}
          title={status?.model.detail || pillLabel}
        >
          <span
            aria-hidden
            className={cn("h-2 w-2 rounded-full", ok ? "bg-success" : "bg-danger")}
          />
          {pillLabel}
        </Link>
        {status?.demo ? <Badge variant="accent">{t("common.demo")}</Badge> : null}
        <IconButton
          icon={
            theme === "dark" ? (
              <Sun size={16} strokeWidth={1.5} />
            ) : (
              <Moon size={16} strokeWidth={1.5} />
            )
          }
          label={theme === "dark" ? t("shell.themeLight") : t("shell.themeDark")}
          onClick={toggle}
        />
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild>
            <button
              type="button"
              className="inline-flex h-9 items-center gap-2 rounded-[6px] px-2 text-small text-text hover:bg-surface-2"
              aria-label={t("shell.userMenu")}
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-accent-soft text-caption font-medium text-accent">
                {(me?.username ?? "?").slice(0, 1).toUpperCase()}
              </span>
              <span className="hidden max-w-[120px] truncate md:inline">{me?.username}</span>
              <ChevronDown size={14} strokeWidth={1.5} aria-hidden />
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

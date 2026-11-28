import {
  Activity,
  ChevronsLeft,
  ChevronsRight,
  ClipboardCheck,
  FileEdit,
  FlaskConical,
  Inbox,
  ScrollText,
  Settings,
  Users,
} from "lucide-react";
import { useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import type { ReactNode } from "react";

import { useStatus } from "@/api/queries";
import { cn } from "@/components/cn";
import { IconButton } from "@/components/IconButton";
import { Tooltip } from "@/components/Tooltip";
import { useT } from "@/i18n/useT";
import type { TranslationKey } from "@/i18n/useT";

interface NavItem {
  to: string;
  key: TranslationKey;
  icon: ReactNode;
}

const PRIMARY_ITEMS: NavItem[] = [
  { to: "/bandeja", key: "nav.bandeja", icon: <Inbox size={20} strokeWidth={1.5} /> },
  { to: "/borradores", key: "nav.borradores", icon: <FileEdit size={20} strokeWidth={1.5} /> },
  { to: "/simulador", key: "nav.simulador", icon: <FlaskConical size={20} strokeWidth={1.5} /> },
  { to: "/pacientes", key: "nav.pacientes", icon: <Users size={20} strokeWidth={1.5} /> },
];

const SECONDARY_ITEMS: NavItem[] = [
  { to: "/auditoria", key: "nav.auditoria", icon: <ScrollText size={20} strokeWidth={1.5} /> },
  { to: "/trazas", key: "nav.trazas", icon: <Activity size={20} strokeWidth={1.5} /> },
  { to: "/evaluacion", key: "nav.evaluacion", icon: <ClipboardCheck size={20} strokeWidth={1.5} /> },
  { to: "/ajustes", key: "nav.ajustes", icon: <Settings size={20} strokeWidth={1.5} /> },
];

const EXPANDED_KEY = "nav-expanded";

function readExpanded(): boolean {
  try {
    return window.localStorage.getItem(EXPANDED_KEY) === "true";
  } catch {
    return false;
  }
}

function persistExpanded(expanded: boolean): void {
  try {
    window.localStorage.setItem(EXPANDED_KEY, String(expanded));
  } catch {
    // Storage may be unavailable (private mode); the rail still works.
  }
}

export function NavRail() {
  const t = useT();
  const { data: status } = useStatus();
  const { pathname } = useLocation();
  const [expanded, setExpanded] = useState(readExpanded);
  const pendingDrafts = status?.counters.pending_drafts ?? 0;

  function toggle() {
    const next = !expanded;
    setExpanded(next);
    persistExpanded(next);
  }

  function renderItem(item: NavItem) {
    const badge = item.to === "/borradores" ? pendingDrafts : 0;
    const isActive = pathname === item.to || pathname.startsWith(`${item.to}/`);
    const link = (
      <NavLink
        to={item.to}
        title={expanded ? undefined : t(item.key)}
        aria-current={isActive ? "page" : undefined}
        className={cn(
          "group relative flex h-11 w-full items-center text-small transition-colors",
          "focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
          expanded ? "justify-start gap-2 px-3" : "justify-center",
          isActive ? "text-accent" : "text-text-muted",
        )}
      >
        {isActive ? (
          <span
            aria-hidden
            data-testid="nav-active-bar"
            className="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 bg-accent"
          />
        ) : null}
        <span
          data-testid="nav-hit-area"
          className={cn(
            "relative flex h-10 w-10 shrink-0 items-center justify-center rounded-[8px] transition-colors",
            isActive
              ? "bg-accent-soft text-accent"
              : "group-hover:bg-surface-2 group-hover:text-text",
          )}
        >
          {item.icon}
          {badge > 0 ? (
            <span
              aria-hidden
              data-testid="nav-count-badge"
              className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] font-medium leading-none text-accent-fg"
            >
              {badge > 99 ? "99+" : badge}
            </span>
          ) : null}
        </span>
        {expanded ? <span className="truncate">{t(item.key)}</span> : null}
      </NavLink>
    );
    return (
      <li key={item.to} className="flex w-full justify-center">
        {expanded ? (
          link
        ) : (
          <Tooltip content={t(item.key)} side="right">
            {link}
          </Tooltip>
        )}
      </li>
    );
  }

  return (
    <nav
      data-testid="app-nav-rail"
      aria-label={t("nav.ariaLabel")}
      className={cn(
        "flex shrink-0 flex-col border-r border-border bg-surface transition-[width] duration-200",
        expanded ? "w-[220px]" : "w-16",
      )}
    >
      <ul className="flex flex-1 flex-col gap-1 py-2">
        {PRIMARY_ITEMS.map(renderItem)}
        <li aria-hidden className="mx-3 my-1 h-px bg-border" role="separator" />
        {SECONDARY_ITEMS.map(renderItem)}
      </ul>
      <div className="flex h-14 items-center justify-center border-t border-border">
        <IconButton
          icon={
            expanded ? (
              <ChevronsLeft size={18} strokeWidth={1.5} />
            ) : (
              <ChevronsRight size={18} strokeWidth={1.5} />
            )
          }
          label={expanded ? t("nav.collapse") : t("nav.expand")}
          onClick={toggle}
        />
      </div>
    </nav>
  );
}

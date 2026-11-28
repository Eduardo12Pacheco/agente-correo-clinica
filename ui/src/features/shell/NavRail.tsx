import {
  Activity,
  ClipboardCheck,
  FileEdit,
  FlaskConical,
  Inbox,
  PanelLeftClose,
  PanelLeftOpen,
  ScrollText,
  Settings,
  Users,
} from "lucide-react";
import { useState } from "react";
import { NavLink } from "react-router-dom";
import type { ReactNode } from "react";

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
  const [expanded, setExpanded] = useState(readExpanded);

  function toggle() {
    const next = !expanded;
    setExpanded(next);
    persistExpanded(next);
  }

  function renderItem(item: NavItem) {
    const link = (
      <NavLink
        to={item.to}
        title={expanded ? undefined : t(item.key)}
        className={({ isActive }) =>
          cn(
            "relative flex h-10 items-center gap-3 rounded-[6px] px-3 text-small transition-colors",
            "focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
            isActive ? "bg-accent-soft text-accent" : "text-text-muted hover:bg-surface-2 hover:text-text",
            !expanded && "justify-center px-0",
          )
        }
      >
        {({ isActive }) => (
          <>
            {isActive ? (
              <span
                aria-hidden
                className="absolute left-0 top-1/2 h-6 w-[3px] -translate-y-1/2 rounded-r-full bg-accent"
              />
            ) : null}
            {item.icon}
            {expanded ? <span className="truncate">{t(item.key)}</span> : null}
          </>
        )}
      </NavLink>
    );
    return (
      <li key={item.to}>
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
      aria-label={t("nav.ariaLabel")}
      className={cn(
        "flex shrink-0 flex-col border-r border-border bg-surface transition-[width] duration-200",
        expanded ? "w-[220px]" : "w-16",
      )}
    >
      <ul className="flex flex-1 flex-col gap-1 px-2 py-2">
        {PRIMARY_ITEMS.map(renderItem)}
        <li aria-hidden className="my-1 h-px bg-border" role="separator" />
        {SECONDARY_ITEMS.map(renderItem)}
      </ul>
      <div className="flex h-14 items-center justify-center border-t border-border">
        <IconButton
          icon={
            expanded ? (
              <PanelLeftClose size={18} strokeWidth={1.5} />
            ) : (
              <PanelLeftOpen size={18} strokeWidth={1.5} />
            )
          }
          label={expanded ? t("nav.collapse") : t("nav.expand")}
          onClick={toggle}
        />
      </div>
    </nav>
  );
}

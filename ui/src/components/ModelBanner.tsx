import { AlertTriangle } from "lucide-react";
import { Link } from "react-router-dom";

import { useT } from "@/i18n/useT";

export function ModelBanner({ detail }: { detail?: string }) {
  const t = useT();
  return (
    <div
      role="status"
      className="flex items-center gap-3 rounded-[10px] border border-warning/40 bg-warning-soft px-4 py-3 text-warning-fg"
    >
      <AlertTriangle size={18} strokeWidth={1.5} aria-hidden />
      <div className="flex flex-1 flex-col">
        <span className="text-small font-medium">{t("states.offlineTitle")}</span>
        <span className="text-caption">{detail ?? t("states.offlineText")}</span>
      </div>
      <Link className="text-small font-medium underline" to="/ajustes">
        {t("shell.modelDownLink")}
      </Link>
    </div>
  );
}

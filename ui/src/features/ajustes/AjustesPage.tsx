import { useState } from "react";

import type { MailAccount } from "@/api/types";
import { useMe } from "@/api/queries";
import { PaneHeader } from "@/components/PaneHeader";
import { useToast } from "@/components/Toast";
import { useT } from "@/i18n/useT";
import { AboutCard } from "@/features/ajustes/AboutCard";
import { AccountDrawer } from "@/features/ajustes/AccountDrawer";
import { AccountsCard } from "@/features/ajustes/AccountsCard";
import { AutoSendSlaCard } from "@/features/ajustes/AutoSendSlaCard";
import { DataCard } from "@/features/ajustes/DataCard";
import { ModelCard } from "@/features/ajustes/ModelCard";
import { PoliciesCard } from "@/features/ajustes/PoliciesCard";

export function AjustesPage() {
  const t = useT();
  const toast = useToast();
  const me = useMe();
  const isAdmin = me.data?.role === "admin";
  const [editing, setEditing] = useState<MailAccount | null>(null);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PaneHeader
        title={t("ajustes.title")}
        subtitle={
          <span className="text-caption text-text-muted">{t("ajustes.subtitle")}</span>
        }
      />
      <div className="min-h-0 flex-1 overflow-auto p-4 scrollbar-thin">
        <div className="flex max-w-[880px] flex-col gap-6">
          <AccountsCard isAdmin={isAdmin} onEdit={setEditing} />
          <ModelCard />
          <AutoSendSlaCard
            isAdmin={isAdmin}
            onSaved={(message) => toast.show(message)}
          />
          <PoliciesCard />
          <DataCard isAdmin={isAdmin} onToast={(message) => toast.show(message)} />
          <AboutCard />
        </div>
      </div>
      <AccountDrawer
        key={editing?.id ?? "none"}
        account={editing}
        onClose={() => setEditing(null)}
        onSaved={(message) => toast.show(message)}
      />
    </div>
  );
}

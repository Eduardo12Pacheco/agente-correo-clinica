import type { Citation } from "@/api/types";
import { Drawer } from "@/components/Drawer";
import { useT } from "@/i18n/useT";

export interface CitationDrawerProps {
  citation: Citation | null;
  onOpenChange: (open: boolean) => void;
}

export function CitationDrawer({ citation, onOpenChange }: CitationDrawerProps) {
  const t = useT();
  return (
    <Drawer
      open={citation !== null}
      onOpenChange={onOpenChange}
      title={t("context.citations")}
    >
      {citation ? (
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1">
            <h3 className="text-h3 text-text">
              [{citation.n}] {citation.title}
            </h3>
            <p className="font-mono text-caption text-text-muted">
              {`${citation.doc_id} · ${citation.chunk_id} · v${citation.version}`}
            </p>
          </div>
          <p className="whitespace-pre-wrap rounded-[6px] border border-border bg-surface-2 p-3 text-small text-text">
            {citation.snippet}
          </p>
        </div>
      ) : null}
    </Drawer>
  );
}

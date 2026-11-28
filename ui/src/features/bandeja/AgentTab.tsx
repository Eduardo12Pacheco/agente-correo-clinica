import { BookOpen, Wrench } from "lucide-react";

import type { Analysis, Citation, ThreadEvent } from "@/api/types";
import { Badge } from "@/components/Badge";
import { ConfidenceMeter } from "@/components/ConfidenceMeter";
import { EmptyState } from "@/components/EmptyState";
import { KeyValue } from "@/components/KeyValue";
import { useT } from "@/i18n/useT";
import {
  categoryLabel,
  identityLabel,
  intentLabel,
  outcomeLabel,
  reasonView,
  toolLabel,
} from "@/features/bandeja/labels";
import { eventLabel } from "@/features/bandeja/SystemEvents";

export interface AgentTabProps {
  analysis: Analysis | null;
  events: ThreadEvent[];
  citations: Citation[];
  onOpenCitation: (citation: Citation) => void;
}

function text(value: unknown): string {
  return typeof value === "string" && value.length > 0 ? value : "";
}

export function AgentTab({
  analysis,
  events,
  citations,
  onOpenCitation,
}: AgentTabProps) {
  const t = useT();
  if (!analysis) {
    return (
      <EmptyState
        icon={<Wrench size={48} strokeWidth={1.25} />}
        title={t("context.analysisEmpty")}
        text={t("context.analysisEmptyText")}
      />
    );
  }
  const policy = analysis.policy;
  const outcome = text(policy.outcome);
  const rule = text(policy.rule_id);
  const reasons = Array.isArray(policy.reasons)
    ? policy.reasons.map(String)
    : [];
  const identity = text(analysis.identity.status);
  const tools = events
    .filter(
      (event) =>
        event.event === "tool.called" || event.event === "tool.blocked",
    )
    .map((event) => ({
      label: eventLabel(event),
      blocked: event.event === "tool.blocked",
    }));

  return (
    <div className="flex flex-col gap-4">
      <KeyValue
        items={[
          {
            key: "intent",
            label: t("context.intent"),
            value: intentLabel(analysis.intent, t),
          },
          {
            key: "language",
            label: t("context.language"),
            value: analysis.language.toUpperCase(),
          },
          {
            key: "category",
            label: t("context.category"),
            value: (
              <span className="flex flex-wrap items-baseline gap-1.5">
                <span>{categoryLabel(analysis.category, t)}</span>
                <code className="font-mono text-[11px] text-text-subtle">
                  {analysis.category}
                </code>
              </span>
            ),
          },
          {
            key: "identity",
            label: t("context.identity"),
            value: identityLabel(identity, t),
          },
        ]}
      />
      <ConfidenceMeter
        value={analysis.intent_confidence}
        label={t("context.confidence")}
      />
      {analysis.risk_flags.length > 0 ? (
        <section className="flex flex-col gap-2">
          <h4 className="text-section-label text-text-muted">
            {t("context.flags")}
          </h4>
          <div className="flex flex-wrap gap-1">
            {analysis.risk_flags.map((flag) => (
              <Badge key={flag} variant="warning">
                {t(`riskFlags.${flag as "low_confidence"}`)}
              </Badge>
            ))}
          </div>
        </section>
      ) : null}
      <section className="flex flex-col gap-2">
        <h4 className="text-section-label text-text-muted">
          {t("context.policy")}
        </h4>
        {outcome ? (
          <KeyValue
            items={[
              {
                key: "outcome",
                label: t("context.rule"),
                value: (
                  <span className="flex flex-wrap items-baseline gap-1.5">
                    <span>{outcomeLabel(outcome, t)}</span>
                    <code className="font-mono text-[11px] text-text-subtle">
                      {rule || "—"} · {outcome}
                    </code>
                  </span>
                ),
              },
              {
                key: "reasons",
                label: t("context.reasons"),
                value:
                  reasons.length > 0 ? (
                    <span className="flex flex-col gap-1">
                      {reasons.map((reason) => {
                        const view = reasonView(reason, t);
                        return (
                          <span
                            key={reason}
                            className="flex flex-wrap items-baseline gap-1.5"
                          >
                            <span>{view.label}</span>
                            <code className="font-mono text-[11px] text-text-subtle">
                              {view.code}
                            </code>
                          </span>
                        );
                      })}
                    </span>
                  ) : (
                    t("context.notAvailable")
                  ),
              },
            ]}
          />
        ) : (
          <p className="text-caption text-text-muted">
            {t("context.policyEmpty")}
          </p>
        )}
      </section>
      <section className="flex flex-col gap-2">
        <h4 className="text-section-label text-text-muted">
          {t("context.tools")}
        </h4>
        {tools.length === 0 ? (
          <p className="text-caption text-text-muted">
            {t("context.toolsEmpty")}
          </p>
        ) : (
          <div className="flex flex-wrap gap-1">
            {tools.map((tool, index) => (
              <Badge
                key={`${tool.label.key}-${index}`}
                variant={tool.blocked ? "danger" : "info"}
              >
                {tool.label.tool
                  ? toolLabel(tool.label.tool, t)
                  : t(`events.${tool.label.key}`)}
              </Badge>
            ))}
          </div>
        )}
      </section>
      <section className="flex flex-col gap-2">
        <h4 className="text-section-label text-text-muted">
          {t("context.citations")}
        </h4>
        {citations.length === 0 ? (
          <p className="text-caption text-text-muted">
            {t("context.citationsEmpty")}
          </p>
        ) : (
          <div className="flex flex-col gap-1">
            {citations.map((citation) => (
              <button
                key={citation.chunk_id}
                type="button"
                onClick={() => onOpenCitation(citation)}
                aria-label={`${t("context.citationOpen")}: [${citation.n}] ${citation.title}`}
                className="flex items-start gap-2 rounded-[6px] px-2 py-1.5 text-left text-caption text-text transition-colors hover:bg-surface-2 focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
              >
                <BookOpen
                  size={14}
                  strokeWidth={1.5}
                  aria-hidden
                  className="mt-0.5 shrink-0 text-accent"
                />
                <span className="min-w-0">
                  <span className="font-mono text-accent">[{citation.n}]</span>{" "}
                  {citation.title}
                </span>
              </button>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

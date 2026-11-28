import type { TranslationKey } from "@/i18n/useT";

const NODE_KEYS: Record<string, TranslationKey> = {
  ingest: "trazas.nodes.ingest",
  parse_mime: "trazas.nodes.parse_mime",
  thread_message: "trazas.nodes.thread_message",
  triage: "trazas.nodes.triage",
  detect_injection: "trazas.nodes.detect_injection",
  classify: "trazas.nodes.classify",
  extract_entities: "trazas.nodes.extract_entities",
  verify_identity: "trazas.nodes.verify_identity",
  agent_draft: "trazas.nodes.agent_draft",
  compose_draft: "trazas.nodes.compose_draft",
  decide_policy: "trazas.nodes.decide_policy",
  send_auto: "trazas.nodes.send_auto",
  queue_draft: "trazas.nodes.queue_draft",
  send_ack: "trazas.nodes.send_ack",
  await_approval: "trazas.nodes.await_approval",
  apply_decision: "trazas.nodes.apply_decision",
  suppress: "trazas.nodes.suppress",
  quarantine: "trazas.nodes.quarantine",
  human_owned: "trazas.nodes.human_owned",
  finalize: "trazas.nodes.finalize",
  draft: "trazas.nodes.draft",
};

type Translate = (key: TranslationKey, params?: Record<string, string | number>) => string;

export function traceNodeLabel(node: string, t: Translate): string {
  const key = NODE_KEYS[node];
  return key ? t(key) : t("trazas.nodes.unknown");
}

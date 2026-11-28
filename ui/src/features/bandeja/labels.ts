import type { TranslationKey } from "@/i18n/useT";
import { shortId } from "@/lib/format";

type Translate = (key: TranslationKey, params?: Record<string, string | number>) => string;

const CATEGORY_KEYS: Record<string, TranslationKey> = {
  request: "categories.request",
  spam: "categories.spam",
  phishing: "categories.phishing",
  bounce: "categories.bounce",
  auto_reply: "categories.auto_reply",
  newsletter: "categories.newsletter",
};

const OUTCOME_KEYS: Record<string, TranslationKey> = {
  suppress: "outcomes.suppress",
  quarantine: "outcomes.quarantine",
  handoff: "outcomes.handoff",
  queue: "outcomes.queue",
  auto_send: "outcomes.auto_send",
  human_owned: "outcomes.human_owned",
};

const IDENTITY_KEYS: Record<string, TranslationKey> = {
  not_requested: "context.identityStatuses.not_requested",
  unverified: "context.identityStatuses.unverified",
  verified: "context.identityStatuses.verified",
  failed: "context.identityStatuses.failed",
  locked: "context.identityStatuses.locked",
};

const INTENT_KEYS: Record<string, TranslationKey> = {
  agendar: "intents.agendar",
  reprogramar: "intents.reprogramar",
  cancelar: "intents.cancelar",
  precios: "intents.precios",
  seguros_reembolso: "intents.seguros_reembolso",
  factura: "intents.factura",
  queja: "intents.queja",
  emergencia: "intents.emergencia",
  privacidad_lopdp: "intents.privacidad_lopdp",
  informacion_general: "intents.informacion_general",
  otro: "intents.otro",
};

const RISK_KEYS: Record<string, TranslationKey> = {
  phishing: "riskFlags.phishing",
  phishing_suspect: "riskFlags.phishing_suspect",
  spam: "riskFlags.spam",
  auto_reply: "riskFlags.auto_reply",
  bulk: "riskFlags.bulk",
  lookalike_domain: "riskFlags.lookalike_domain",
  link_mismatch: "riskFlags.link_mismatch",
  urgency_language: "riskFlags.urgency_language",
  auth_fail: "riskFlags.auth_fail",
  dangerous_attachment: "riskFlags.dangerous_attachment",
  spoofed_internal_sender: "riskFlags.spoofed_internal_sender",
  injection_visible: "riskFlags.injection_visible",
  injection_hidden: "riskFlags.injection_hidden",
  zero_width_text: "riskFlags.zero_width_text",
  identity_unverified: "riskFlags.identity_unverified",
  identity_failed: "riskFlags.identity_failed",
  identity_locked: "riskFlags.identity_locked",
  sender_mismatch_other_patient: "riskFlags.sender_mismatch_other_patient",
  sender_not_registered_email: "riskFlags.sender_not_registered_email",
  reply_to_mismatch: "riskFlags.reply_to_mismatch",
  p3_request: "riskFlags.p3_request",
  medical_advice_request: "riskFlags.medical_advice_request",
  emergency: "riskFlags.emergency",
  complaint: "riskFlags.complaint",
  privacy_request: "riskFlags.privacy_request",
  low_confidence: "riskFlags.low_confidence",
  language_unsupported: "riskFlags.language_unsupported",
  attachment_oversized: "riskFlags.attachment_oversized",
  attachment_unreadable: "riskFlags.attachment_unreadable",
  multiple_recipients: "riskFlags.multiple_recipients",
  high_risk_action: "riskFlags.high_risk_action",
  ungrounded_fact: "riskFlags.ungrounded_fact",
  output_blocked: "riskFlags.output_blocked",
  empty_body: "riskFlags.empty_body",
  ticket_tag_untrusted: "riskFlags.ticket_tag_untrusted",
  stale: "riskFlags.stale",
  released_from_quarantine: "riskFlags.released_from_quarantine",
};

const SUBJECT_KEYS: Record<string, TranslationKey> = {
  message: "subjectTypes.message",
  thread: "subjectTypes.thread",
  draft: "subjectTypes.draft",
  ticket: "subjectTypes.ticket",
  run: "subjectTypes.run",
  patient: "subjectTypes.patient",
  user: "subjectTypes.user",
  settings: "subjectTypes.settings",
  audit: "subjectTypes.audit",
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function isUuid(value: string): boolean {
  return UUID.test(value);
}

export function categoryLabel(value: string, t: Translate): string {
  const key = CATEGORY_KEYS[value];
  return key ? t(key) : value;
}

export function outcomeLabel(value: string, t: Translate): string {
  const key = OUTCOME_KEYS[value];
  return key ? t(key) : value;
}

export function identityLabel(value: string, t: Translate): string {
  const key = IDENTITY_KEYS[value];
  return key ? t(key) : value;
}

export function intentLabel(value: string, t: Translate): string {
  const key = INTENT_KEYS[value];
  return key ? t(key) : value;
}

export function riskFlagLabel(value: string, t: Translate): string {
  const key = RISK_KEYS[value];
  return key ? t(key) : value;
}

/** Human Spanish name for a registry tool id; unknown ids fall back to the raw id. */
export function toolLabel(value: string, t: Translate): string {
  const key = `toolNames.${value}` as TranslationKey;
  const label = t(key);
  return label === key ? value : label;
}

export function subjectTypeLabel(value: string, t: Translate): string {
  const key = SUBJECT_KEYS[value];
  return key ? t(key) : value;
}

export interface ActorView {
  label: string;
  id: string | null;
}

export function actorView(actor: string, t: Translate): ActorView {
  if (actor.startsWith("agent:")) {
    const runId = actor.slice("agent:".length);
    return {
      label: `${t("actors.agent")} · ${t("actors.triage")}`,
      id: runId ? shortId(runId) : null,
    };
  }
  if (actor === "draft_service") {
    return { label: t("actors.draftService"), id: null };
  }
  if (actor === "ack_service") {
    return { label: t("actors.ackService"), id: null };
  }
  if (actor === "scheduler") {
    return { label: t("actors.scheduler"), id: null };
  }
  if (actor === "recepcion") {
    return { label: t("actors.reception"), id: null };
  }
  if (actor === "clinician") {
    return { label: t("actors.clinician"), id: null };
  }
  if (actor === "admin") {
    return { label: t("actors.admin"), id: null };
  }
  if (actor === "system" || actor === "") {
    return { label: t("actors.system"), id: null };
  }
  if (isUuid(actor)) {
    return { label: t("actors.system"), id: shortId(actor) };
  }
  return { label: actor, id: null };
}

export interface ReasonView {
  label: string;
  code: string;
}

/** Translate one `key=value` policy reason; the raw code stays as secondary text. */
export function reasonView(reason: string, t: Translate): ReasonView {
  const [key, ...rest] = reason.split("=");
  const value = rest.join("=");
  switch (key) {
    case "sender_is_clinic":
      return { label: t("policyReasons.senderIsClinic"), code: reason };
    case "category":
      return {
        label: t("policyReasons.category", { value: categoryLabel(value, t) }),
        code: reason,
      };
    case "thread_status":
      return {
        label: t("policyReasons.threadStatus", { value: value }),
        code: reason,
      };
    case "emergency":
      return { label: t("policyReasons.emergency"), code: reason };
    case "identity":
      return {
        label: t("policyReasons.identity", { value: identityLabel(value, t) }),
        code: reason,
      };
    case "privacy_request":
      return { label: t("policyReasons.privacyRequest"), code: reason };
    case "flag":
      return {
        label: t("policyReasons.flag", { value: riskFlagLabel(value, t) }),
        code: reason,
      };
    case "intent":
      return {
        label: t("policyReasons.intent", { value: intentLabel(value, t) }),
        code: reason,
      };
    case "proposed_actions":
      return {
        label: t("policyReasons.proposedActions", { count: Number(value) || value }),
        code: reason,
      };
    case "draft_class":
      return {
        label: t("policyReasons.draftClass", { value: value }),
        code: reason,
      };
    case "language":
      return {
        label: t("policyReasons.language", { value: value.toUpperCase() }),
        code: reason,
      };
    case "autosend_passed":
      return { label: t("policyReasons.autosendPassed"), code: reason };
    case "no_autosend_pass":
      return { label: t("policyReasons.noAutosendPass"), code: reason };
    case "risk_flags":
      return { label: t("policyReasons.riskFlags"), code: reason };
    case "autosend_failed":
      return {
        label: t("policyReasons.autosendFailed", { value: value }),
        code: reason,
      };
    default:
      return { label: t("policyReasons.unknown"), code: reason };
  }
}

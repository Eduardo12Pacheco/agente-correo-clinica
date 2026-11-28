import type {
  Analysis,
  ClinicalView,
  DraftDetail,
  DraftSummary,
  PatientDetail,
  ThreadDetail,
  ThreadEvent,
  ThreadMessage,
  ThreadSummary,
  Ticket,
} from "@/api/types";

export const ME = { username: "recepcion", role: "recepcion", csrf_token: "csrf-token" };

export function makeThread(overrides: Partial<ThreadSummary> = {}): ThreadSummary {
  return {
    id: "t-1",
    subject: "Consulta de precio de limpieza",
    from_addr: "andrea@example.com",
    from_name: "Andrea Vera",
    preview: "Buenos días, quisiera saber cuánto cuesta una limpieza.",
    last_message_at: "2026-12-01T09:05:00-05:00",
    status: "bot",
    folder: "INBOX",
    ticket: "CEI-2026-000001",
    sla_due_at: "2026-12-01T11:00:00-05:00",
    sla_state: "on_time",
    intent: "precios",
    category: "request",
    flags: [],
    risk_level: "low",
    patient_id: null,
    unread: true,
    ...overrides,
  };
}

export function makeTicket(overrides: Partial<Ticket> = {}): Ticket {
  return {
    id: "ticket-1",
    number: "CEI-2026-000001",
    kind: "general",
    priority: "normal",
    status: "open",
    sla_due_at: "2026-12-01T11:00:00-05:00",
    sla_state: "at_risk",
    first_response_at: null,
    ...overrides,
  };
}

export function makeMessage(overrides: Partial<ThreadMessage> = {}): ThreadMessage {
  return {
    id: "m-1",
    direction: "in",
    kind: "in",
    message_id_header: "<m-1@paciente.example>",
    in_reply_to: null,
    from_addr: "andrea@example.com",
    from_name: "Andrea Vera",
    to: ["citas@ceibo-dental.example"],
    cc: [],
    subject: "Consulta de precio de limpieza",
    date: "2026-12-01T09:05:00-05:00",
    body_new: "Buenos días, quisiera saber cuánto cuesta una limpieza.",
    quoted_text: "",
    attachments: [],
    banners: [],
    hidden_spans: [],
    status: "processed",
    category: "request",
    ...overrides,
  };
}

export function makeAnalysis(overrides: Partial<Analysis> = {}): Analysis {
  return {
    language: "es",
    category: "request",
    intent: "precios",
    intent_confidence: 0.95,
    intent_source: "agreement",
    risk_flags: [],
    security: { category: "request" },
    identity: { status: "not_requested", attempts: 0 },
    policy: { outcome: "auto_send", rule_id: "R13", reasons: ["eligible_informational"] },
    created_at: "2026-12-01T09:05:10-05:00",
    ...overrides,
  };
}

export function makeEvent(overrides: Partial<ThreadEvent> = {}): ThreadEvent {
  return {
    seq: 10,
    ts: "2026-12-01T09:05:05-05:00",
    actor: "agent:run-1",
    event: "tool.called",
    payload: { tool: "get_price", risk: "low", max_class: "P0" },
    ...overrides,
  };
}

export function makeDetail(overrides: Partial<ThreadDetail> = {}): ThreadDetail {
  const thread = overrides.thread ?? makeThread();
  return {
    thread,
    messages: overrides.messages ?? [makeMessage()],
    analysis: overrides.analysis === undefined ? makeAnalysis() : overrides.analysis,
    ticket: overrides.ticket === undefined ? makeTicket() : overrides.ticket,
    events: overrides.events ?? [],
    run_id: overrides.run_id === undefined ? "run-1" : overrides.run_id,
    trace_id: overrides.trace_id === undefined ? "trace-1" : overrides.trace_id,
  };
}

export function makePatient(overrides: Partial<PatientDetail> = {}): PatientDetail {
  return {
    id: "P0007",
    full_name: "Andrea Vera",
    phone: "+593 99 000 1007",
    email: "andrea.vera@paciente.example",
    preferred_branch: "URD",
    insurer: "Seguros Andinos Demo",
    is_minor: false,
    next_appointment: null,
    erased_at: null,
    cedula: "2812345678",
    sex: "F",
    birth_date: "1990-03-15",
    consent_lopdp_at: "2026-11-01T10:00:00-05:00",
    guardian_name: null,
    appointments: [],
    mails_count: 3,
    clinical_available: true,
    ...overrides,
  };
}

export function makeClinical(overrides: Partial<ClinicalView> = {}): ClinicalView {
  return {
    patient_id: "P0007",
    classification: "P3",
    allergies: "penicilina",
    treatment_plan: "Limpieza semestral",
    notes: "CANARY-P3-P0007",
    last_diagnosis: "Gingivitis leve",
    lock_banner: "Información clínica restringida",
    ...overrides,
  };
}

export function makeDraftSummary(overrides: Partial<DraftSummary> = {}): DraftSummary {
  return {
    id: "d-1",
    thread_id: "t-1",
    message_id: "m-1",
    ticket: "CEI-2026-000001",
    subject: "Re: Consulta de precio de limpieza",
    from_addr: "andrea@example.com",
    to: ["andrea@example.com"],
    intent: "precios",
    status: "pending",
    flags: [],
    flag_labels: [],
    confidence: 0.95,
    proposed_actions_count: 0,
    created_at: "2026-12-01T09:05:10-05:00",
    sla_due_at: "2026-12-01T11:00:00-05:00",
    sla_state: "on_time",
    risk_level: "low",
    stale: false,
    revision_count: 0,
    ...overrides,
  };
}

export function makeDraftDetail(overrides: Partial<DraftDetail> = {}): DraftDetail {
  return {
    id: "d-1",
    thread_id: "t-1",
    message_id: "m-1",
    ticket: "CEI-2026-000001",
    patient_id: "P0007",
    status: "pending",
    subject: "Re: Consulta de precio de limpieza",
    body_text: "Estimado/a Andrea: el precio es $40.00 [1].",
    recipients: ["andrea@example.com"],
    cc: [],
    in_reply_to: "<m-1@paciente.example>",
    references: [],
    flags: ["identity_unverified"],
    flag_labels: ["Identidad sin verificar"],
    confidence: 0.9,
    policy: { outcome: "queue", rule_id: "R08" },
    citations: [
      {
        n: 1,
        title: "Servicios y precios",
        doc_id: "servicios-y-precios",
        chunk_id: "servicios-y-precios#2",
        version: 1,
        snippet: "Limpieza dental (profilaxis) — 45 minutos — $40.00",
      },
    ],
    proposed_actions: [],
    sla_due_at: "2026-12-01T11:00:00-05:00",
    sla_state: "on_time",
    risk_level: "medium",
    stale: false,
    can_approve: true,
    revisions: [
      {
        id: "rev-0",
        rev: 0,
        author_kind: "agent",
        user_id: null,
        body_text: "Estimado/a Andrea: el precio es $40.00 [1].",
        subject: "Re: Consulta de precio de limpieza",
        diff: {},
        diff_stats: {},
        created_at: "2026-12-01T09:05:10-05:00",
      },
    ],
    message: {
      id: "m-1",
      thread_id: "t-1",
      from_addr: "andrea@example.com",
      to: ["citas@ceibo-dental.example"],
      cc: [],
      subject: "Consulta de precio de limpieza",
      date: "2026-12-01T09:05:00-05:00",
      body_text: "Buenos días, quisiera saber cuánto cuesta una limpieza.",
      quoted_text: "",
      attachments: [],
    },
    analysis: {
      language: "es",
      category: "request",
      intent: "precios",
      intent_confidence: 0.95,
      intent_source: "agreement",
      risk_flags: [],
      security: {},
      identity: { status: "not_requested" },
      policy: { outcome: "queue", rule_id: "R14" },
      created_at: "2026-12-01T09:05:10-05:00",
    },
    diff: {},
    run_id: "run-1",
    trace_id: "trace-1",
    ...overrides,
  };
}

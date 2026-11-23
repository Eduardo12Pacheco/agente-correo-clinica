/** Typed REST contracts mirrored from the FastAPI schemas (S51). */

export interface DiffSegment {
  op: "equal" | "insert" | "delete";
  text: string;
}


export type Role = "recepcion" | "clinician" | "admin";

export interface Me {
  username: string;
  role: Role;
  csrf_token: string;
}

export interface LoginResponse {
  username: string;
  role: Role;
  csrf_token: string;
}

export interface Problem {
  type: string;
  title: string;
  status: number;
  detail: string;
  code: string;
}

export interface ModelPill {
  ok: boolean;
  provider: string;
  model: string;
  detail: string;
}

export interface MailboxStatus {
  account_id: string;
  connected: boolean;
  mode: string;
  last_ok_at: string | null;
  last_error: string | null;
}

export interface Counters {
  pending_drafts: number;
  at_risk: number;
  breached: number;
}

export interface Status {
  model: ModelPill;
  mailbox: MailboxStatus;
  counters: Counters;
  demo: boolean;
  clock: string;
  version: string;
}

export interface Health {
  status: string;
  version: string;
}

export interface Ready {
  db: string;
  migrations: string;
  kb_index: string;
  vector_index: string;
  model: string;
}

// ---------------------------------------------------------------- tickets
export interface Ticket {
  id: string;
  number: string;
  kind: string;
  priority: string;
  status: string;
  sla_due_at: string | null;
  sla_state: string;
  first_response_at: string | null;
}

// ---------------------------------------------------------------- threads
export interface Banner {
  kind: "phishing" | "injection" | "auto_reply" | "quarantine";
  text: string;
}

export interface Attachment {
  filename: string;
  content_type: string;
  size: number;
  kind: string;
  note: string | null;
  flags: string[];
}

export interface ThreadSummary {
  id: string;
  subject: string;
  from_addr: string;
  from_name: string | null;
  preview: string;
  last_message_at: string;
  status: string;
  folder: string;
  ticket: string | null;
  sla_due_at: string | null;
  sla_state: string | null;
  intent: string | null;
  category: string | null;
  flags: string[];
  risk_level: string;
  patient_id: string | null;
  unread: boolean;
}

export interface ThreadMessage {
  id: string;
  direction: string;
  kind: string;
  message_id_header: string | null;
  in_reply_to: string | null;
  from_addr: string;
  from_name: string | null;
  to: string[];
  cc: string[];
  subject: string;
  date: string;
  body_new: string;
  quoted_text: string;
  attachments: Attachment[];
  banners: Banner[];
  status: string;
  category: string | null;
}

export interface Analysis {
  language: string;
  category: string;
  intent: string;
  intent_confidence: number;
  intent_source: string;
  risk_flags: string[];
  security: Record<string, unknown>;
  identity: Record<string, unknown>;
  policy: Record<string, unknown>;
  created_at: string;
}

export interface ThreadEvent {
  seq: number;
  ts: string;
  actor: string;
  event: string;
  payload: Record<string, unknown>;
}

export interface ThreadDetail {
  thread: ThreadSummary;
  messages: ThreadMessage[];
  analysis: Analysis | null;
  ticket: Ticket | null;
  events: ThreadEvent[];
}

export interface ThreadList {
  items: ThreadSummary[];
  next_cursor: string | null;
}

// ----------------------------------------------------------------- drafts
export interface Citation {
  n: number;
  title: string;
  doc_id: string;
  chunk_id: string;
  version: number;
  snippet: string;
}

export interface ProposedAction {
  kind: string;
  args: Record<string, unknown>;
  human_text: string;
  risk: string;
  idempotency_key: string;
}

export interface DraftSummary {
  id: string;
  thread_id: string;
  message_id: string;
  ticket: string | null;
  subject: string;
  from_addr: string;
  to: string[];
  intent: string | null;
  status: string;
  flags: string[];
  flag_labels: string[];
  confidence: number;
  proposed_actions_count: number;
  created_at: string;
  sla_due_at: string | null;
  sla_state: string | null;
  risk_level: string;
  stale: boolean;
  revision_count: number;
}

export interface DraftList {
  items: DraftSummary[];
  next_cursor: string | null;
}

export interface Revision {
  id: string;
  rev: number;
  author_kind: string;
  user_id: string | null;
  body_text: string;
  subject: string;
  diff: { segments?: DiffSegment[]; stats?: { added: number; removed: number } };
  diff_stats: { added?: number; removed?: number };
  created_at: string;
}

export interface DraftMessage {
  id: string;
  thread_id: string | null;
  from_addr: string;
  to: string[];
  cc: string[];
  subject: string;
  date: string;
  body_text: string;
  quoted_text: string;
  attachments: Attachment[];
}

export interface DraftUpdateResponse {
  revision: number;
  diff: { segments?: DiffSegment[]; stats?: { added: number; removed: number } };
  stats: { added: number; removed: number };
  warnings: string[];
}

export interface DraftDetail {
  id: string;
  thread_id: string;
  message_id: string;
  ticket: string | null;
  patient_id: string | null;
  status: string;
  subject: string;
  body_text: string;
  recipients: string[];
  cc: string[];
  in_reply_to: string | null;
  references: string[];
  flags: string[];
  flag_labels: string[];
  confidence: number;
  policy: Record<string, unknown>;
  citations: Citation[];
  proposed_actions: ProposedAction[];
  sla_due_at: string | null;
  sla_state: string | null;
  risk_level: string;
  stale: boolean;
  can_approve: boolean;
  revisions: Revision[];
  message: DraftMessage | null;
  analysis: Analysis | null;
  diff: { segments?: DiffSegment[]; stats?: { added: number; removed: number } };
}

// --------------------------------------------------------------- patients
export interface Appointment {
  id: string;
  patient_id: string;
  practitioner_id: string;
  service_code: string;
  branch: string;
  starts_at: string;
  ends_at: string;
  status: string;
}

export interface PatientSummary {
  id: string;
  full_name: string;
  phone: string;
  email: string;
  preferred_branch: string | null;
  insurer: string | null;
  is_minor: boolean;
  next_appointment: Appointment | null;
  erased_at: string | null;
}

export interface PatientDetail extends PatientSummary {
  cedula: string;
  sex: string;
  birth_date: string;
  consent_lopdp_at: string | null;
  guardian_name: string | null;
  appointments: Appointment[];
  mails_count: number;
  clinical_available: boolean;
}

export interface PatientList {
  items: PatientSummary[];
}

export interface ClinicalView {
  patient_id: string;
  classification: "P3";
  allergies: string;
  treatment_plan: string;
  notes: string;
  last_diagnosis: string;
  lock_banner: string;
}

// -------------------------------------------------------------- simulator
export interface SimulatorMessage {
  id: string;
  direction: string;
  kind: string;
  folder: string;
  uid: number;
  from_addr: string;
  to: string[];
  subject: string;
  date: string;
  body_text: string;
  message_id_header: string | null;
  in_reply_to: string | null;
  thread_id: string | null;
  status: string;
  attachments: Attachment[];
}

export interface SimulatorMailbox {
  address: string;
  folder: string;
  items: SimulatorMessage[];
}

export interface Scenario {
  id: string;
  title: string;
  category: string;
  intent: string | null;
  language: string;
  outcome: string;
  adversarial: boolean;
}

export interface ScenarioList {
  items: Scenario[];
}

export interface SimulatorAccepted {
  message_id: string;
  run_id: string;
}

export interface SimulatorEmailPayload {
  from: string;
  to?: string;
  subject: string;
  body: string;
  in_reply_to?: string;
  references?: string[];
  attachment_sample?: "none" | "pdf" | "image";
}

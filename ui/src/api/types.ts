/** Typed REST contracts mirrored from the FastAPI schemas (S51). */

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

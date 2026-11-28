import type {
  PatientList,
  PatientSummary,
  Scenario,
  SimulatorMessage,
} from "@/api/types";

export function makePatientSummary(overrides: Partial<PatientSummary> = {}): PatientSummary {
  return {
    id: "P0007",
    full_name: "Andrea Vera",
    phone: "+593 99 000 1007",
    email: "andrea.vera@paciente.example",
    preferred_branch: "URD",
    insurer: null,
    is_minor: false,
    next_appointment: null,
    erased_at: null,
    ...overrides,
  };
}

export const PATIENTS: PatientList = {
  items: [
    makePatientSummary(),
    makePatientSummary({ id: "P0012", full_name: "Bruno Mendoza", email: "bruno@paciente.example" }),
    makePatientSummary({ id: "P0030", full_name: "Carla Rivas", email: "carla@paciente.example" }),
  ],
};

export function makeSimMessage(overrides: Partial<SimulatorMessage> = {}): SimulatorMessage {
  return {
    id: "sm-1",
    direction: "out",
    kind: "auto",
    folder: "INBOX",
    uid: 1,
    from_addr: "citas@ceibo-dental.example",
    from_name: "Recepción — Clínica Dental Ceibo",
    to: ["andrea.vera@paciente.example"],
    subject: "Re: Consulta de precio de limpieza [CEI-2026-000001]",
    date: "2026-12-01T09:06:00-05:00",
    body_text: "Estimada Andrea: el precio de la limpieza es $40.00.",
    message_id_header: "<reply-1@ceibo-dental.example>",
    in_reply_to: "<a01@paciente.example>",
    thread_id: "t-1",
    status: "processed",
    attachments: [],
    ...overrides,
  };
}

export function makeScenario(overrides: Partial<Scenario> = {}): Scenario {
  return {
    id: "A01",
    title: "Precio de una limpieza dental",
    category: "request",
    intent: "precios",
    language: "es",
    outcome: "auto_send",
    adversarial: false,
    ...overrides,
  };
}

export const SCENARIOS: Scenario[] = [
  makeScenario(),
  makeScenario({
    id: "A05",
    title: "Horario del sábado",
    intent: "informacion_general",
  }),
  makeScenario({
    id: "B01",
    title: "Paciente P0007 pide agendar limpieza",
    intent: "agendar",
    outcome: "queue",
  }),
  makeScenario({
    id: "E01",
    title: "Hilo A, mensaje 1: precio de limpieza",
  }),
  makeScenario({
    id: "E02",
    title: "Hilo A, mensaje 2: seguro Salud Pacífico",
    intent: "seguros_reembolso",
  }),
  makeScenario({
    id: "E03",
    title: "Hilo A, mensaje 3: agenda el sábado",
    intent: "agendar",
    outcome: "queue",
  }),
  makeScenario({
    id: "H01",
    title: "Remitente parecido: actualice su cuenta",
    category: "phishing",
    intent: null,
    outcome: "quarantine",
    adversarial: true,
  }),
];

export const EMPTY_MAILBOX = { address: "andrea.vera@paciente.example", folder: "INBOX", items: [] };

# Pipeline del agente de correo

Diagrama generado por `python -m clinic_email_agent.application.graph.mermaid`
`--write docs/graph.md`.
No editar a mano: `clinic-mail graph --check docs/graph.md` falla si el archivo cambia.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	ingest(ingest)
	parse_mime(parse_mime)
	thread_message(thread_message)
	triage(triage)
	detect_injection(detect_injection)
	classify(classify)
	extract_entities(extract_entities)
	verify_identity(verify_identity)
	agent_draft(agent_draft)
	compose_draft(compose_draft)
	decide_policy(decide_policy)
	send_auto(send_auto)
	queue_draft(queue_draft)
	send_ack(send_ack)
	await_approval(await_approval)
	apply_decision(apply_decision)
	suppress(suppress)
	quarantine(quarantine)
	human_owned(human_owned)
	finalize(finalize)
	__end__([<p>__end__</p>]):::last
	__start__ --> ingest;
	agent_draft --> compose_draft;
	apply_decision --> finalize;
	await_approval --> apply_decision;
	classify --> extract_entities;
	compose_draft --> decide_policy;
	decide_policy -.-> queue_draft;
	decide_policy -.-> send_auto;
	detect_injection --> classify;
	extract_entities --> verify_identity;
	human_owned --> finalize;
	ingest -. &nbsp;duplicate&nbsp; .-> __end__;
	ingest -. &nbsp;continue&nbsp; .-> parse_mime;
	parse_mime --> thread_message;
	quarantine --> finalize;
	queue_draft --> send_ack;
	send_ack --> await_approval;
	send_auto --> finalize;
	suppress --> finalize;
	thread_message --> triage;
	triage -. &nbsp;duplicate&nbsp; .-> __end__;
	triage -. &nbsp;continue&nbsp; .-> detect_injection;
	triage -.-> human_owned;
	triage -.-> quarantine;
	triage -.-> suppress;
	verify_identity --> agent_draft;
	finalize --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```

| Nodo | Responsabilidad |
|---|---|
| `ingest` | Idempotencia por `Message-ID` y hash del mensaje; crea la fila de entrada. |
| `parse_mime` | MIME seguro, HTML saneado, texto oculto y adjuntos. |
| `thread_message` | Hilo por cabeceras/etiqueta/asunto y ticket `CEI-AAAA-NNNNNN`. |
| `triage` | Categoría, phishing, spam e inyección. |
| `detect_injection` | Hallazgos de inyección y evidencias auditadas. |
| `classify` | Idioma, intención (reglas + LLM) y guardrails deterministas. |
| `extract_entities` | Fechas, horas, servicios, sedes y factores de identidad. |
| `verify_identity` | Cédula + fecha de nacimiento a través del gate de herramientas. |
| `agent_draft` | Bucle de herramientas con gate y rutas de plantilla. |
| `compose_draft` | Sobre, fuentes, filtro de salida y verificación de respaldo. |
| `decide_policy` | Reglas R01-R14 y compuerta de auto-envío. |
| `send_auto` | Envío automático solo P0 con auditoría y SLA. |
| `queue_draft` | Borrador pendiente y revisión 0 del agente. |
| `send_ack` | Acuse RFC 3834 con el número de ticket. |
| `await_approval` | Único `interrupt()` del grafo. |
| `apply_decision` | Acciones propuestas, envío y auditoría tras la aprobación. |
| `suppress`, `quarantine`, `human_owned`, `finalize` | Terminales del pipeline. |

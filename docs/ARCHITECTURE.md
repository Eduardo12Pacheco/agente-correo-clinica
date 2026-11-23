# Arquitectura

> Documento en construcción. La versión completa se publica en la tarea T23.
> Clínica ficticia con datos sintéticos — demostración de portafolio.

`agente-correo-clinica` sigue arquitectura hexagonal con tres capas y una única dirección
de dependencias: `adapters → application → domain`.

```mermaid
flowchart LR
    subgraph Adapters
        CLI[CLI clinic-mail]
        API[FastAPI + SSE]
        UI[React SPA]
        MAIL[Simulador / IMAP / SMTP]
        LLM[Ollama / OpenAI / Fake]
        DB[(SQLite + sqlite-vec + FTS5)]
    end
    subgraph Application
        GRAPH[LangGraph: nodos y aristas]
        PORTS[Puertos Protocol]
        SERVICES[Servicios de aplicación]
    end
    subgraph Domain
        MODELS[Modelos y enums]
        POLICY[Políticas P0–P4, identidad, auto-envío]
        SECURITY[Detectores de seguridad]
        KB[Calendario, cédula, tickets]
    end

    CLI --> Application
    API --> Application
    UI --> API
    MAIL --> PORTS
    LLM --> PORTS
    DB --> PORTS
    GRAPH --> POLICY
    GRAPH --> SECURITY
    SERVICES --> DOMAIN
    PORTS --> DOMAIN
```

## Reglas

- `domain/` es puro: solo biblioteca estándar y pydantic; sin I/O ni LangChain.
- `application/` orquesta casos de uso, define los puertos y el grafo; no importa adapters.
- `adapters/` implementa puertos, API, CLI y persistencia.
- Los contratos se verifican con `lint-imports` en local y en CI (`.importlinter`).

## Pipeline de correo

Cada mensaje recorre un `StateGraph` de LangGraph con estado JSON tipado
(`MailState`) y un checkpoint `SqliteSaver` por hilo, de modo que una aprobación
pendiente sobrevive a un reinicio del proceso.

```mermaid
flowchart TD
    START([inicio]) --> ingest
    ingest -->|duplicado| END([fin])
    ingest --> parse_mime --> thread_message --> triage
    triage -->|suprimir| suppress
    triage -->|cuarentena| quarantine
    triage -->|humano| human_owned
    triage --> detect_injection --> classify --> extract_entities --> verify_identity
    verify_identity --> agent_draft --> compose_draft --> decide_policy
    decide_policy -->|auto-envío| send_auto
    decide_policy -->|cola| queue_draft --> send_ack --> await_approval
    await_approval --> apply_decision
    send_auto --> finalize
    apply_decision --> finalize
    suppress --> finalize
    quarantine --> finalize
    human_owned --> finalize
    finalize --> END
```

Puntos de control:

- **Idempotencia**: `ingest` deduplica por `Message-ID` y por hash del mensaje;
  un reintento tras un fallo reutiliza la fila y sigue; tres fallos la estacionan.
- **Seguridad**: `triage` corre los detectores antes de cualquier LLM; el texto
  oculto nunca entra al prompt y va envuelto en delimitadores con nonce.
- **Herramientas**: `agent_draft` solo ejecuta herramientas a través del
  `ToolGate`; las mutaciones vuelven como `ProposedAction` y no tocan la base.
- **Aprobación**: `await_approval` es el único `interrupt()` del grafo; el
  operador edita (revisión con diff), aprueba o rechaza y `apply_decision`
  ejecuta las acciones idempotentes y envía el correo con `GuardedSender`.
- **Auditoría y trazas**: cada nodo abre un span y publica `pipeline.step`; las
  decisiones y los bloqueos quedan en la cadena de auditoría.

El diagrama canónico se genera con
`python -m clinic_email_agent.application.graph.mermaid --write docs/graph.md`;
un test de arquitectura falla si el archivo commiteado difiere.

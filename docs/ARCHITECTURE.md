# Arquitectura

> Clínica ficticia con datos sintéticos — demostración de portafolio.

`agente-correo-clinica` es un producto hexagonal: un núcleo de dominio puro, una capa de
aplicación que orquesta casos de uso y un borde de adaptadores que habla HTTP, correo, SQLite y
modelos. La regla es una sola dirección de dependencias, `adapters → application → domain`,
verificada por `import-linter` (`.importlinter`) en local y en CI.

## Capas

| Capa | Responsabilidad | Puede importar |
|---|---|---|
| `domain/` | Entidades, enums, clasificación P0–P4, reglas R01–R14, identidad, phishing, inyección, intenciones, calendario y SLA. | Biblioteca estándar y `pydantic`. |
| `application/` | Puertos `Protocol`, plantillas, herramientas y su puerta, servicios, grafo LangGraph, evaluación, SDK. | `domain` y stdlib. Nunca adaptadores ni LangChain. |
| `adapters/` | LLM, embeddings, MIME, correo, persistencia, RAG, API, CLI, observabilidad y configuración. | `application`, `domain` y bibliotecas externas. |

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

## Mapa de módulos

- `domain/`: `enums`, `models`, `errors`, `clock`, `calendar`, `cedula`, `tickets`, `language`,
  `dates_es`, `entities`, `intent_rules`, `threading`, `security/*` y `policy/*`.
- `application/ports/`: `llm`, `embeddings`, `mail`, `parser`, `repositories`, `knowledge`,
  `secrets`, `events`, `rawstore`, `audit` y `tracing`.
- `application/tools/`: registro, esquemas pydantic y `ToolGate`; ninguna herramienta devuelve P3.
- `application/services/`: ingesta, borradores, acuses, SLA, auditoría, trazas, privacidad,
  tickets, límites de tasa y `GuardedSender`.
- `application/graph/`: `state.py` (estado JSON), `nodes/`, `builder.py`, `runner.py` y `mermaid.py`.
- `application/eval/`: escenarios, runner, métricas, reporte y comparación del corpus.
- `adapters/`: `llm`, `embeddings`, `mime`, `mail`, `persistence`, `rag`, `secrets`, `api`,
  `cli`, `observability` y `config`.

## Flujo de un correo

Cada mensaje recorre un `StateGraph` de LangGraph con estado JSON tipado (`MailState`) y un
checkpoint `SqliteSaver` por hilo. El diagrama canónico se genera con
`clinic-mail graph --mermaid` en [graph.md](graph.md); un test falla si el archivo commiteado
difiere del grafo compilado.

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

1. **Ingesta**: `ingest` deduplica por `Message-ID` y por hash del `.eml`; el archivo se guarda
   direccionado por contenido en `${CLINIC_HOME}/mail/raw/<aa>/<sha256>.eml`. La hora de
   recepción la aporta el buzón (`INTERNALDATE` de IMAP o la entrega del simulador) y rige el
   hilo, el ticket y su SLA; no se sustituye por el reloj del proceso.
2. **Parseo**: `StdlibEmailParser` limita tamaño, profundidad y número de partes, convierte HTML
   a texto visible, separa texto oculto, citas, firmas y adjuntos PDF.
3. **Hilo y ticket**: `thread_message` resuelve `In-Reply-To`/`References`, etiqueta `[CEI-…]`
   o asunto normalizado, y asigna un ticket transaccional `CEI-AAAA-NNNNNN` con su SLA.
4. **Triaje**: los detectores deterministas deciden suprimir, poner en cuarentena o continuar.
   El texto oculto y los adjuntos marcados nunca entran al prompt; el texto visible se envuelve
   en delimitadores con nonce.
5. **Comprensión**: `classify` combina el clasificador de reglas con el LLM y calcula confianza
   por acuerdo; `extract_entities` interpreta fechas y horas en español; `verify_identity`
   valida cédula + fecha de nacimiento a través de la puerta de herramientas.
6. **Borrador**: `agent_draft` ejecuta como máximo seis herramientas a través de `ToolGate`,
   construye hechos citables y propone acciones mutadoras sin ejecutarlas. `compose_draft`
   aplica filtro de salida y verificación de fundamento.
7. **Decisión**: `decide_policy` evalúa R01–R14 en orden; solo R13 puede producir `auto_send`.
   Todo lo demás se encola o se deriva a una persona, con acuse RFC 3834 cuando aplica.
8. **Aprobación**: el operador edita (revisión con diff), aprueba o rechaza. Al aprobar se
   ejecutan las acciones propuestas de forma idempotente y `GuardedSender` vuelve a filtrar el
   texto final antes de enviarlo.
9. **Cierre**: se actualiza el estado del mensaje y del hilo, se cierra el span y se publican
   los eventos SSE; la cadena de auditoría registra cada paso con payloads sin P1–P3.

## Secuencia de aprobación

```mermaid
sequenceDiagram
    autonumber
    participant P as Paciente
    participant G as Grafo LangGraph
    participant D as SQLite
    participant U as Operador (UI)
    participant S as SenderPort
    P->>G: correo entrante
    G->>D: borrador pending + revisión 0
    G->>U: SSE draft.created
    G-->>G: interrupt({draft_id, ticket})
    U->>D: PUT /drafts/{id} (texto + diff)
    U->>G: POST /drafts/{id}/approve
    G->>D: filtro de salida + acciones idempotentes
    G->>S: correo final (In-Reply-To, ticket)
    G->>D: draft.sent + mail.sent + auditoría
    G-->>U: SSE draft.updated
```

El nodo `await_approval` solo llama a `interrupt()` y no tiene efectos: al reanudar se
reejecuta desde el inicio. La decisión final se lee de la base de datos, no del payload de
reanudación. Un reinicio del proceso conserva la aprobación pendiente porque el checkpoint y los
borradores viven en SQLite.

## Persistencia y datos

- `${CLINIC_HOME:-<datos de usuario>/agente-correo-clinica}/clinic.sqlite` con WAL,
  `synchronous=NORMAL`, `foreign_keys=ON` y `busy_timeout=5000`.
- Migraciones Alembic en `adapters/persistence/migrations/`, aplicadas al arrancar `serve`.
- Checkpoints del grafo en `checkpoints.sqlite`, separado de los datos de negocio.
- Cada columna ORM declara `info={"classification": "P0"…"P4"}`; un test de arquitectura falla
  si falta una etiqueta.
- Auditoría append-only con `hash = sha256(prev_hash + canonical_json(row))`; triggers de
  SQLite rechazan `UPDATE` y `DELETE`. `clinic-mail audit verify` detecta la primera fila rota.
- Trazas por corrida con spans por nodo (duración, estado, herramientas, decisiones) y
  `detail_json` redactado.

## Puertos y adaptadores

Los puertos son `Protocol`s: `ChatModelPort`, `EmbeddingPort`, `MailboxPort`, `SenderPort`,
`EmailParserPort`, `KnowledgePort`, `RawStorePort`, `EventBusPort`, `AuditPort`, `TracerPort`,
`SecretsPort` y los repositorios. Esto permite tres modos sin tocar el núcleo:

- **Modelo**: `fake` determinista (tests/CI), `ollama` local (por defecto) y `openai` opcional
  con clave solo desde `OPENAI_API_KEY`.
- **Correo**: simulador SQLite, GreenMail local y IMAP/SMTP real detrás de un flag.
- **Almacenamiento**: SQLite + `sqlite-vec`/FTS5 y respaldo vectorial en Python puro cuando la
  extensión no está disponible.

## Despliegue

`clinic-mail serve` levanta FastAPI y sirve la SPA construida desde el mismo proceso. La imagen
Docker y los bundles PyInstaller incluyen UI, datos sintéticos, corpus, escenarios, KB y
migraciones; la guía de empaquetado está en [PACKAGING.md](PACKAGING.md). Las decisiones de
arquitectura se registran en [`adr/`](adr/).

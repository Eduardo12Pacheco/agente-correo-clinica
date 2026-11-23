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

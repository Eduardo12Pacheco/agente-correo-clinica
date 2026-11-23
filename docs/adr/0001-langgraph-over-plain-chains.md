# ADR 0001 — LangGraph en lugar de cadenas simples

- Estado: aceptado
- Fecha: 2026-11-22

## Contexto

El agente de correo debe encadenar ingesta, análisis MIME, detección de seguridad,
clasificación, verificación de identidad, uso de herramientas con control de permisos,
redacción, decisión de política y aprobación humana. Varias etapas son condicionales y una
de ellas debe pausar la ejecución hasta que una persona de recepción apruebe o rechace un
borrador, incluso si el proceso se reinicia entre la pausa y la reanudación.

Una cadena lineal de llamadas al modelo no ofrece interrupciones duraderas, reanudación con
`Command(resume=...)` ni un estado tipado inspeccionable por la consola y las trazas.

## Decisión

Usar `langgraph` (`StateGraph`) con un estado `TypedDict` estrictamente serializable a JSON,
nodos explícitos, aristas condicionales y `SqliteSaver` como checkpointer. La aprobación
humana se implementa con `interrupt()` dentro de un nodo sin efectos secundarios y se
reanuda con `Command(resume=...)`; cada ejecución usa un hilo `msg-<uuid>`. El grafo vive en
`application/graph/` y solo depende de puertos, nunca de adaptadores.

Se fija `LANGGRAPH_STRICT_MSGPACK=true` antes de importar LangGraph para que cualquier objeto
no serializable falle de forma temprana.

## Consecuencias

- La conversación sobrevive reinicios del proceso y el operador puede retomar una aprobación.
- El estado permite trazar cada nodo, sus duraciones y las decisiones de política.
- Hay más complejidad operativa (checkpointer, hilos, migraciones) y una dependencia de la
  API de LangGraph; se mitiga con pruebas de integración de interrupción y reanudación y con
  la exportación Mermaid versionada en `docs/graph.md`.
- El estado JSON-only obliga a serializar y reconstruir modelos de dominio en los nodos.

## Alternativas consideradas

- **Cadena lineal de LangChain**: sencilla, pero sin pausas duraderas ni reanudación tras un
  reinicio.
- **Máquina de estados propia**: control total, pero reinventa checkpoints, streaming y la
  semántica de interrupciones, con más superficie de error.
- **Orquestador externo (Temporal, Celery)**: potente, pero exige infraestructura y rompe el
  requisito local-first sin servidores obligatorios.

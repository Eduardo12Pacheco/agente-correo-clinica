"""Mermaid export of the compiled pipeline graph (S41)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

_HEADER = """# Pipeline del agente de correo

Diagrama generado por `python -m clinic_email_agent.application.graph.mermaid`
`--write docs/graph.md`.
No editar a mano: `clinic-mail graph --check docs/graph.md` falla si el archivo cambia.

```mermaid
"""

_NODE_TABLE = """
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
"""


def export(graph: Any) -> str:
    """Return the committed Markdown document with a fenced Mermaid block."""
    mermaid = graph.get_graph().draw_mermaid()
    return f"{_HEADER}{mermaid}{_NODE_TABLE}"


def write(graph: Any, path: Path) -> None:
    """Write the export to ``path``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(export(graph), encoding="utf-8")


def _main() -> None:
    import argparse  # noqa: PLC0415 - only used by the module entry point
    import importlib  # noqa: PLC0415 - keeps the application layer adapter-free

    parser = argparse.ArgumentParser(description="Export the pipeline graph as Mermaid.")
    parser.add_argument("--write", type=Path, required=True)
    args = parser.parse_args()
    build_container = importlib.import_module(
        "clinic_email_agent.adapters.container"
    ).build_container
    container = build_container()
    try:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(export(container.runner.graph), encoding="utf-8")
    finally:
        container.close()


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    _main()


__all__ = ["export", "write"]

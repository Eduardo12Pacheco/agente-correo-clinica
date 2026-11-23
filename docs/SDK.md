# SDK público de `agente-correo-clinica`

`clinic_email_agent` expone una fachada pequeña y estable para usar el agente de
correo desde Python sin pasar por la CLI ni por la API HTTP. Todo lo demás
(adaptadores, repositorios, grafo) es interno.

> Clínica ficticia con datos sintéticos — demostración de portafolio.

## Instalación

```bash
uv add agente-correo-clinica
# o desde un wheel del release
uv tool install agente-correo-clinica
```

## Superficie pública

El contrato está fijado por `tests/unit/test_public_api.py` +
`tests/fixtures/public_api.json`: `__all__` y las firmas de la fachada cambian
solo con una decisión explícita.

```python
from clinic_email_agent import (
    AgentSettings,
    AgentEvent,
    ClinicMailAgent,
    DraftStatus,
    DraftView,
    FixedClock,
    HandleResult,
    InboundEmail,
    create_agent,
)
```

- `create_agent(settings=None, **ports) -> ClinicMailAgent`
- `ClinicMailAgent.from_settings(settings, *, llm, embeddings, mailbox, sender, clock)`
- `.handle_email(bytes | InboundEmail, account_id="sim") -> HandleResult`
- `.stream_email(...) -> Iterator[AgentEvent]`
- `.list_drafts(status=None) -> list[DraftView]`
- `.get_draft(id) -> DraftView`
- `.approve_draft(id, operator, body_text=None) -> DraftView`
- `.reject_draft(id, operator, reason, handoff=False) -> DraftView`
- `.process_directory(path) -> list[HandleResult]`
- `.verify_audit() -> ChainStatus`
- `.close()`

`AgentSettings` es el mismo modelo `pydantic-settings` de la CLI, con prefijo
`CLINIC_` (ver [CONFIGURATION.md](CONFIGURATION.md)).

## Ejemplo mínimo

```python
from clinic_email_agent import InboundEmail, create_agent

agent = create_agent()  # Ollama local por defecto
try:
    result = agent.handle_email(
        InboundEmail(
            from_="Paciente <paciente@correo-ejemplo.example>",
            subject="Precio de limpieza",
            body="¿Cuánto cuesta una limpieza dental?",
        )
    )
    print(result.outcome, result.ticket, result.draft_id)
finally:
    agent.close()
```

`outcome` usa los valores del dominio: `auto_send`, `queue`, `handoff`,
`suppress`, `quarantine` o `human_owned`. Un `queue`/`handoff` crea un borrador
pendiente y envía el acuse con el número `CEI-AAAA-NNNNNN`.

## Eventos tipados

`HandleResult.events` y `stream_email()` contienen solo los modelos públicos:
`EmailReceived`, `EmailParsed`, `SecurityAssessed`, `IntentClassified`,
`IdentityChecked`, `ToolCalled`, `DraftCreated`, `PolicyDecided`, `EmailSent`,
`DraftApproved` y `DraftRejected`. Cada uno lleva `type` como discriminante.

```python
for event in agent.stream_email(open("correo.eml", "rb").read()):
    print(event.type)
```

## Cola de aprobación

```python
from clinic_email_agent import DraftStatus

pending = agent.list_drafts(DraftStatus.PENDING)
draft = agent.get_draft(pending[0].id)
print(draft.subject, draft.proposed_actions, draft.sla_due_at)

agent.approve_draft(draft.id, "recepcion", body_text=draft.body_text)
agent.reject_draft(draft.id, "recepcion", "El paciente pidió llamada", handoff=True)
```

El filtro de salida se vuelve a ejecutar al aprobar. Si bloquea el texto, la API devuelve el
conflicto con las violaciones y el borrador permanece pendiente; desde el SDK se propaga el
error de política y no se envía nada. La edición previa crea una revisión con diff en la
auditoría.

## Puertos personalizados

Los puertos son `Protocol`s; se pueden inyectar sin heredar de nada:

```python
class PrintingSender:
    def send(self, message): ...
    def health(self): ...


agent = create_agent(settings, sender=PrintingSender())
```

`llm`, `embeddings`, `mailbox`, `sender` y `clock` se aceptan en
`from_settings`/`create_agent`. Esto permite tests deterministas, canales
propios o un reloj simulado (`FixedClock`).

## Ejemplos ejecutables

```bash
uv run python examples/01_process_eml.py
uv run python examples/02_approval_flow.py
uv run python examples/03_custom_ports.py
```

Los tres usan solo nombres de `__all__`, un directorio temporal y el modelo
`fake`, por lo que funcionan sin red ni claves.

## Límites conocidos

- `from_settings` construye los adaptadores SQLite del producto; el ciclo de
  vida es explícito (`close()`).
- `mailbox` admite el simulador, GreenMail y servidores IMAP reales; el adaptador real se
  habilita con `CLINIC_MAIL_REAL_ENABLED=true` y se documenta en [CHANNELS.md](CHANNELS.md).
- El SDK no expone el `Container` interno como contrato estable; `.container`
  existe solo para CLI/tests.

Ver también [ARCHITECTURE.md](ARCHITECTURE.md), [POLICY.md](POLICY.md) y
[CONFIGURATION.md](CONFIGURATION.md).

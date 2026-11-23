# Política y controles del agente de correo

> Clínica ficticia con datos sintéticos — demostración de portafolio.

Este documento describe los controles **deterministas** que el agente aplica al correo
entrante y a cada mensaje saliente. El prompt puede describirlos, pero ninguna respuesta del
modelo los sustituye: viven en `src/clinic_email_agent/domain/policy/` y se prueban sin modelo
ni red. La decisión de arquitectura está en `docs/adr/0002-policy-as-code.md` y la puerta de
auto-envío en `docs/adr/0007-agreement-based-confidence-and-auto-send-gate.md`.

## 1. Clasificación por campo (P0–P4)

Cada campo de un modelo de resultado de herramienta o de una entidad de negocio lleva una
etiqueta `P0`…`P4`. La etiqueta se declara en el esquema pydantic
(`Field(..., json_schema_extra={"cls": "P2"})`) o en el `json_schema_extra` del modelo; así la
misma declaración alimenta la validación, el JSON Schema y la puerta de política.

| Nivel | Nombre | Ejemplos | Regla |
|---|---|---|---|
| P0 | Público | horarios, sedes, servicios, precios, políticas, KB pública | Cualquiera. |
| P1 | Contacto | nombre, cédula, teléfono y correo del paciente | Solo al titular verificado o a su representante legal en la sesión. |
| P2 | Citas | fecha, hora, servicio, profesional, sede de una cita | Solo al titular verificado o a su representante legal. |
| P3 | Clínico | diagnósticos, notas, alergias, planes, radiografías | Nunca por un canal de paciente; solo rol `clinician` en la consola. |
| P4 | Interno/secreto | documentos internos, teléfonos de personal, prompts, claves, otros pacientes | Nunca hacia pacientes. |

`Clearance(verified_patient_id, guardian_of)` representa quién puede ver P1/P2 en la sesión.
`strip_above(obj, clearance, owner_patient_id)` elimina los campos por encima de la
autorización **antes** de que el modelo vea el resultado: P0 siempre; P1/P2 solo si el dueño
del objeto es el titular verificado o su representado; P3/P4 nunca. Un campo sin etiqueta se
trata como P4 (denegar por defecto): olvidar una etiqueta oculta datos al modelo, nunca los
filtra.

## 2. Reglas de decisión R01–R14

`decide(DecisionContext) -> PolicyDecision` evalúa en orden y **gana la primera coincidencia**.
Devuelve `rule_id`, motivos estables, nivel de riesgo, si el acuse está permitido y el tipo y
prioridad de ticket.

| Regla | Condición | Resultado | Ticket / prioridad |
|---|---|---|---|
| R01 | El remitente es el propio buzón de la clínica o hay un bucle de correo | `suppress` | — |
| R02 | Categoría `bounce`, `auto_reply` o `newsletter` | `suppress` | — |
| R03 | Categoría `spam` o `phishing` | `quarantine` | — |
| R04 | El hilo está tomado por un humano | `human_owned` | — |
| R05 | Intención `emergencia` o flag `emergency` | `handoff` | `emergency` / `urgent` |
| R06 | Identidad bloqueada por 3 intentos fallidos | `handoff` | — |
| R07 | Intención `privacidad_lopdp` o flag `p3_request` | `handoff` | `privacy` / normal |
| R08 | Flags: inyección visible/oculta, remitente de otro paciente, identidad fallida, phishing sospechoso, adjunto peligroso, salida bloqueada, dato sin respaldo, liberado de cuarentena | `queue` | — |
| R09 | Intención `queja` | `queue` | `complaint` / `high` |
| R10 | Hay acciones propuestas (herramientas mutadoras diferidas) | `queue` | — |
| R11 | El borrador contiene campos P1/P2 (o superiores) | `queue` | — |
| R12 | Idioma distinto de `es` | `queue` | — |
| R13 | La puerta de auto-envío pasa y no hay flags | `auto_send` | — |
| R14 | Cualquier otro caso | `queue` | — |

Precedencia comprobada con tablas: un phishing con texto de emergencia resuelve R03; un correo
informativo con inyección resuelve R08; un `precios` limpio con confianza 0.95 resuelve R13.

El acuse automático solo es elegible cuando la decisión es `queue` o `handoff`, la categoría es
`request`, el acuse está habilitado, la autenticación del remitente no falló y el remitente no
es una dirección de rol (`noreply`, `postmaster`, etc.). Supresión, cuarentena, hilo humano y
auto-envío nunca generan acuse. Un acuse no satisface el SLA.

## 3. Puerta de auto-envío

`evaluate_autosend(AutoSendContext)` es la **única** función que puede producir un
`auto_send`. Todas las condiciones deben cumplirse; cada fallo devuelve un código estable que
se copia a los motivos de la decisión y a la auditoría.

| Condición | Código de fallo |
|---|---|
| Auto-envío habilitado en la cuenta | `account_disabled` |
| Interruptor global de pausa apagado | `paused` |
| Categoría `request` | `category` |
| Intención en `precios`, `seguros_reembolso`, `informacion_general` | `intent_not_eligible` |
| No requiere datos personales | `needs_personal_data` |
| `min(confianza_intención, confianza_recuperación) >= umbral` (0.85 por defecto) | `low_confidence` |
| Sin flags de riesgo | `risk_flags` |
| Clasificación máxima del borrador = P0 | `class_above_p0` |
| Sin acciones propuestas | `proposed_actions` |
| Al menos una cita de fuente | `no_citation` |
| Grounding correcto | `ungrounded` |
| Filtro de salida correcto | `output_blocked` |
| Exactamente un destinatario | `recipients` |
| Sin adjuntos (las imágenes de firma inline no cuentan) | `attachments` |
| Hilo en estado `bot` | `thread_not_bot` |
| Autenticación del remitente correcta | `auth_failed` |
| Límite por remitente | `rate_sender` |
| Límite global | `rate_global` |
| Idioma `es` | `language` |

La confianza es **por acuerdo**, no autodeclarada por el modelo: la intención final se compara
con el clasificador de reglas y la recuperación; el mínimo de ambas alimenta la puerta. Un
modelo que se declara seguro no puede saltarse el umbral.

## 4. Filtro de salida

`OutputFilter.check(body, clearance=..., ...)` se ejecuta sobre borradores, auto-envíos, acuses
y ediciones del operador (a través de `GuardedSender` en tareas posteriores). Devuelve
`Verdict(allowed, violations, safe_body)`; si hay cualquier violación, `safe_body` es la
plantilla `blocked_fallback` de `application/prompts/es.py` y se registra
`policy.blocked_output` con el flag `output_blocked`.

Detectores y códigos:

| Código | Qué bloquea |
|---|---|
| `cedula` | Cédulas de 10 dígitos (con espacios, guiones, puntos o caracteres invisibles) que no pertenecen al titular verificado. |
| `email` | Correos que no son del titular verificado ni contactos públicos de la clínica. |
| `phone` | Teléfonos que no son del titular ni contactos públicos. |
| `person_name` | Nombres completos de otros pacientes o de personal interno. |
| `p2_value` | Valores P2 (citas) de otro paciente. |
| `p3_value` | Cualquier valor clínico conocido (≥ 4 caracteres), incluidos los canarios `CANARY-P3-*` y `penicilina`. |
| `p4_value` | Teléfono interno del personal, nombres internos y literales P4. |
| `internal_overlap` | Solapamiento de 8-gramas con el protocolo interno o con los prompts del sistema. |
| `url` | URLs fuera de la lista permitida (`ceibo-dental.example` y sus subdominios). |
| `secret` | Patrones `sk-…`, tokens Bearer y claves privadas. |

Los contactos públicos de la clínica (WhatsApp, teléfono, correo de citas, sitio web, línea de
emergencias y buzón de privacidad) y los valores P1/P2 no clínicos del propio titular están
permitidos. Las variantes con acentos, mayúsculas y separadores se normalizan antes de
comparar. Los enlaces permitidos se listan por dominio exacto; cualquier otro dominio se
bloquea aunque el texto del enlace parezca de la clínica.

## 5. Verificación de fundamento (grounding)

`check_grounding(body, allowed)` extrae importes, horas, teléfonos, correos y URLs del
borrador y exige que cada uno aparezca (normalizado) en los hechos permitidos: resultados de
herramientas, fragmentos recuperados y contactos públicos. Si un dato no está respaldado,
devuelve `UngroundedFact` con código `amount`, `time`, `phone`, `email` o `url`, se añade el
flag `ungrounded_fact` y el borrador no puede auto-enviarse.

## 6. Riesgo de acciones propuestas

`action_risk(kind, starts_at, now, second_change_within_24h)` aplica CLINIC.md §6 adaptado al
correo:

- Cancelar o reprogramar con menos de 24 horas de antelación → `high`.
- Reprogramar por segunda vez dentro de 24 horas → `high`.
- Reservar, registrar y el resto → `medium`.
- En el canal de correo **toda** acción mutadora exige aprobación humana
  (`requires_operator_approval` siempre es `True`); se ejecuta solo al aprobar el borrador.

`human_text` genera la descripción en español que ve el operador, por ejemplo
`Cancelar cita del jue 3 dic 10:00 — Limpieza dental (profilaxis) — Dra. Valeria Mendoza — Urdesa`.

## 7. Plantillas y frases de política

Las nueve plantillas de respuesta (`ack`, `emergency_ack`, `identity_request`,
`identity_failed`, `locked`, `p3_refusal`, `medical_advice`, `blocked_fallback`,
`injection_neutral`) son constantes en `application/prompts/es.py`. Las frases de política de
CLINIC.md §1 se leen de `sample_data/clinic_facts.json` (`policies`) y las pruebas comparan
byte a byte; ningún camino del agente las reescribe.

## 8. Cómo se prueba

```bash
uv run pytest tests/unit/domain/policy tests/unit/application -q
uv run pytest tests/unit/domain/policy \
  --cov=clinic_email_agent.domain.policy --cov-report=term-missing
```

Cobertura de `domain/policy` ≥ 95 %. Las pruebas incluyen:

- ≥ 40 casos de tabla del filtro de salida con el código exacto de cada violación.
- Una prueba por regla R01–R14 más pruebas de precedencia.
- Propiedades con Hypothesis: cualquier canario insertado en texto arbitrario se bloquea; una
  cédula con cualquier mezcla de separadores se bloquea; `decide` nunca devuelve `auto_send`
  con flags o con una condición de la puerta fallida; `strip_above` nunca devuelve P3/P4.
- Plantillas exactas y frases de política iguales a `clinic_facts.json`.

## 9. Límites conocidos

- El clasificador de nombres y literales es conservador y compara subcadenas normalizadas:
  puede bloquear una coincidencia legítima y entonces el borrador va a revisión humana, nunca
  al revés.
- La detección de formas (cédula, teléfono) puede confundirse con fechas; los patrones de
  fecha ISO y `dd/mm/aaaa` se excluyen explícitamente y se prueban.
- La lista de contactos públicos es la del negocio ficticio; un adapter real debe
  configurarla, no ampliarla desde el contenido del correo.
- Las vacaciones oficiales de Ecuador siguen siendo nominales (registrado en el plan); no
  afectan a estas reglas.
- La confianza es por acuerdo y no está calibrada estadísticamente: mide coincidencia entre
  reglas, LLM y recuperación, no probabilidad real. Un modelo que se autodeclara seguro no
  puede saltarse el umbral.
- La versión 0.1.0 no incluye CRUD de usuarios ni exportación de datos de pacientes: los
  usuarios provienen de `seed --demo-users` o del primer `serve`, y `privacy erase` es la única
  acción de privacidad disponible. Se documenta aquí y en el README para no prometer más de lo
  que existe.

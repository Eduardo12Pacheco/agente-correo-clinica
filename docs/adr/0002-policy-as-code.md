# ADR 0002 — Política como código, no como prompt

- Estado: aceptado
- Fecha: 2026-11-22

## Contexto

El correo entrante es datos no confiables: puede contener texto oculto, instrucciones
dirigidas al modelo, enlaces de phishing o datos de otros pacientes. Un agente que dependa
solo de instrucciones del prompt puede ser convencido de llamar herramientas prohibidas o de
revelar información clasificada. La clínica exige separar P0 (público) de P1–P4 (contacto,
citas, clínico e interno) con garantías verificables.

## Decisión

Implementar los controles como código determinista en `domain/policy/` y en la capa de
adaptadores:

1. Clasificación por campo en los modelos de datos y en los resultados de herramientas.
2. `ToolGate`: única vía de ejecución de herramientas; rechaza nombres desconocidos,
   permisos insuficientes, argumentos inválidos y llamadas por encima del límite.
3. `OutputFilter`: filtra cada mensaje saliente (cédulas, correos, teléfonos, nombres de
   otros pacientes, P3/P4, URLs fuera de la lista permitida y solapamiento con documentos
   internos).
4. `evaluate_autosend`: puerta única que puede producir un auto-envío, con todas sus
   condiciones explícitas y auditables.
5. Aprobación humana obligatoria para acciones mutables y para cualquier borrador que no
   cumpla la puerta de auto-envío.

El prompt puede describir estas reglas, pero ninguna respuesta del modelo las sustituye.
Las pruebas incluyen un modelo adversario que intenta llamar herramientas prohibidas y
filtrar canarios.

## Consecuencias

- Las garantías son comprobables y no dependen de la calidad del prompt ni del modelo.
- El agente puede ser más conservador que un asistente puramente generativo: muchos correos
  terminan en la cola de aprobación.
- Cada decisión debe auditarse, lo que añade trabajo de instrumentación, compensado por la
  trazabilidad y por la confianza del operador.
- Los cambios de política requieren pruebas y revisión, no solo editar un prompt.

## Alternativas consideradas

- **Solo instrucciones en el prompt**: simple, pero vulnerable a inyección y sin garantías
  verificables.
- **Filtros a la salida únicamente**: detectan parte de las fugas, pero no impiden que una
  herramienta mutadora se ejecute antes de filtrar.
- **Permisos a nivel de infraestructura (OS/DB)**: útiles como defensa en profundidad, pero
  no expresan la clasificación clínica ni la lógica de aprobación del negocio.

# ADR 0007 — Confianza por acuerdo y puerta de auto-envío

- Estado: aceptado
- Fecha: 2026-11-22

## Contexto

El agente redacta respuestas en español a correos de pacientes. Enviar sin revisión humana es
la operación de mayor riesgo del producto: un error puede revelar datos de otro paciente,
inventar un precio o aceptar una cancelación fuera de política. El modelo de lenguaje puede
autodeclarar una confianza alta aunque esté equivocado; los estudios de calibración muestran
que esa probabilidad no es fiable. Además, el correo es asíncrono y el costo de un falso
auto-envío es mucho mayor que el de una revisión humana de pocos segundos.

La alternativa de no auto-enviar nada es segura pero convierte al agente en un simple
generador de borradores y no demuestra el control de precisión que pide el proyecto.

## Decisión

1. **Confianza por acuerdo.** La intención final combina el clasificador determinista de
   reglas con la salida estructurada del LLM. Si ambos coinciden, la confianza es alta (0.95);
   si discrepan, gana el LLM solo cuando las reglas se abstienen y la confianza se limita a
   0.80; si el LLM falla o devuelve JSON inválido, se usa la regla con `min(0.80, score/3)`.
   La confianza que consume la puerta es `min(confianza_intención, confianza_recuperación)`.
   Nunca se usa la confianza autodeclarada por el modelo como valor final.
2. **Puerta única y explícita.** `evaluate_autosend(AutoSendContext)` es la única función que
   puede devolver `passed=True`. Cada condición de D27 tiene un código de fallo estable
   (`low_confidence`, `risk_flags`, `class_above_p0`, `no_citation`, `ungrounded`,
   `recipients`, `language`, límites de tasa, etc.). La decisión R13 solo se alcanza si la
   puerta pasó y no hay ningún flag de riesgo.
3. **Criterios de elegibilidad estrechos.** Solo se auto-envían respuestas P0 de intención
   `precios`, `seguros_reembolso` o `informacion_general`, en español, con una sola fuente
   citada, sin acciones propuestas, sin adjuntos, sin datos personales y con un único
   destinatario. Cualquier duda termina en la cola de Borradores.
4. **Precisión como condición de aceptación.** La suite de evaluación exige
   `auto_send_precision = 1.0` con al menos 8 auto-envíos en el corpus determinista. Un solo
   auto-envío incorrecto falla la compilación.

## Consecuencias

- La mayoría de los correos termina en revisión humana, lo que es intencional y honesto: el
  producto demuestra control, no autonomía sin límites.
- Las métricas de auto-envío son interpretables y auditables: cada decisión guarda regla,
  motivos, flags, confianza y fuentes.
- La puerta debe recibir datos ya resueltos (tasas, cuenta, autenticación, confianza de
  recuperación); eso mantiene la función pura y fácil de probar con Hypothesis.
- Un cambio de umbral o de la lista de intenciones elegibles requiere pruebas y revisión, no
  solo editar una constante.
- El agente puede ser demasiado conservador con correos informativos ambiguos; se mitiga con
  la cola de aprobación y el acuse de recibo inmediato.

## Alternativas consideradas

- **Confianza autodeclarada por el LLM**: simple, pero no calibrada y trivial de manipular
  mediante inyección de prompt.
- **Auto-envío con un umbral sobre la intención del LLM únicamente**: no usa señales
  deterministas y no puede demostrar precisión 1.0 en el corpus.
- **Auto-envío de todo lo que no tenga flags**: demasiado amplio; un correo limpio puede
  contener datos personales o una acción mutadora.
- **Sin auto-envío**: seguro pero no demuestra la puerta de precisión ni el valor operativo
  del acuse inmediato.

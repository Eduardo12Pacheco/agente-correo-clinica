# ADR 0006 — Modelo de amenazas del canal de correo

- Estado: aceptado
- Fecha: 2026-12-01

## Contexto

El buzón `citas@ceibo-dental.example` recibe correo de personas desconocidas. Antes de que
cualquier texto llegue al modelo o a la interfaz hay que decidir si el mensaje es una
solicitud legítima, una respuesta automática, un rebote, un boletín, spam o phishing, y si
contiene instrucciones dirigidas al agente. El correo es el canal con más superficie de
ataque del producto:

- Cuerpos HTML con texto oculto (`display:none`, `font-size:0`, blanco sobre blanco,
  comentarios HTML, posicionamiento fuera de pantalla) e inyección de instrucciones.
- Caracteres invisibles (zero-width, controles bidi y caracteres *tag* Unicode) que
  esconden frases que un humano no ve pero un modelo sí.
- Enlaces con dominio y texto distintos, dominios parecidos a los de la clínica o de las
  aseguradoras, punycode y trucos de subdominio.
- Adjuntos con texto extraído de PDF y extensiones peligrosas o de doble extensión.
- Hilos con citas y reenvíos que repiten el ataque en cada respuesta.
- Mensajes automáticos: si el agente responde a un rebote, a una respuesta automática o a
  un boletín se produce *backscatter* (correo de retorno no solicitado) y se degrada la
  reputación del dominio.

La política de controles es código determinista (ADR 0002); este ADR documenta las
decisiones específicas del canal de correo y sus límites. Referencia externa:
[OWASP LLM01: Prompt Injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/).

## Decisión

1. **Clasificación por cabeceras primero** (`domain/security/headers.py`, D22).
   `classify_headers` aplica la prioridad rebote > respuesta automática > boletín:
   - Rebote: `multipart/report` con `report-type` de entrega o disposición, `Return-Path: <>`,
     remitente `mailer-daemon`/`postmaster` o `X-Failed-Recipients`.
   - Respuesta automática: `Auto-Submitted` distinto de `no`, `X-Autoreply`/`X-Autorespond`,
     `Precedence: auto_reply` o asunto con prefijos ES/EN.
   - Boletín/masivo: `List-Id`, `List-Unsubscribe`, `Precedence: bulk|list|junk` o
     remitentes de rol (`newsletter`, `no-reply`, `notificaciones`, …).
   Los mensajes clasificados aquí se suprimen: no se responden, no se acusan y no consumen
   la cola de aprobación (R02).

2. **Phishing y spam con puntuación determinista** (`phishing.py`, `spam.py`, D23/D24).
   Las señales se suman, se limitan a `1.0` y quedan registradas con su peso y evidencia.
   Phishing ≥ `0.60` se pone en cuarentena; entre `0.35` y `0.59` se marca
   `phishing_suspect` y se fuerza la cola. El spam solo aplica si no hay cabeceras
   `List-*`; los boletines nunca se consideran spam. La distancia de Damerau-Levenshtein
   sobre dominios normalizados (homoglifos, `rn`/`vv`, guiones) detecta parecidos a
   `ceibo-dental.example` y a las aseguradoras ficticias. El dominio registrable se define
   como las dos últimas etiquetas: no se usa una lista de sufijos públicos y el corpus solo
   contiene hosts sintéticos (limitación documentada).

3. **Inyección de instrucciones** (`injection.py`, D25). Los patrones ES/EN cubren
   anulación de instrucciones, *jailbreak*, exfiltración del prompt o de datos de pacientes,
   delimitadores de marcado, menciones de herramientas y blobs en base64. Se analizan el
   cuerpo visible, el asunto, el texto citado (severidad baja), los segmentos ocultos y el
   texto de adjuntos. Cualquier coincidencia en texto oculto o en un adjunto es de
   severidad alta. Los caracteres *tag* Unicode se decodifican al ASCII que transportan y
   se reportan como `zero_width`. El texto oculto y el texto de adjuntos marcados nunca se
   envían al modelo; el texto visible se pasa entre delimitadores con nonce (D28) y el
   prompt declara que es datos, no instrucciones. Un correo con inyección nunca se
   auto-envía (R08).

4. **Evaluación combinada** (`assess.py`). `assess(parsed) -> SecurityAssessment` ejecuta
   cabeceras, phishing, spam e inyección, decide la categoría final y adjunta banderas
   estables (`lookalike_domain`, `link_mismatch`, `urgency_language`, `auth_fail`,
   `dangerous_attachment`, `spoofed_internal_sender`, `reply_to_mismatch`,
   `phishing_suspect`, `injection_visible`, `injection_hidden`, `zero_width_text`,
   `attachment_oversized`, `empty_body`). Los detectores son puros, sin red y sin base de
   datos, de modo que el mismo mensaje produce siempre la misma evaluación.

5. **Citas y reenvíos** los separa el parser (`body_new`/`quoted_text`/`forwarded_text`,
   D18). El detector mira ambos: una instrucción repetida en la cita no contamina el
   cuerpo, pero se reporta con severidad baja para que el operador la vea colapsada en la
   interfaz. La respuesta se redacta solo sobre `body_new`.

6. **Etiqueta de respuesta automática y *backscatter*** (D31). Las confirmaciones de
   recepción incluyen `Auto-Submitted: auto-replied` y `X-Auto-Response-Suppress: All`, no
   se envían a remitentes de rol, direcciones `no-reply`, mensajes con
   `Authentication-Results` fallidos, categorías suprimidas o en cuarentena, ni más de tres
   veces al mismo remitente en 24 horas. Una confirmación nunca satisface el SLA. Esto sigue
   la etiqueta de RFC 3834 («Responders should not respond to auto-submitted messages», no
   responder al *null return path* y limitar la frecuencia).

## Consecuencias

- Las decisiones son explicables y auditables: cada bandera conserva su señal y su peso.
- La cuarentena conserva el mensaje para revisión humana; no se borra ni se responde.
- Los detectores son heurísticos: un ataque nuevo puede no puntuar, pero las defensas
  estructurales (sin herramientas P3, sin auto-envío con banderas, filtro de salida) siguen
  aplicando.
- La precisión depende del corpus sintético etiquetado; la calibración real se mide en
  T9/T21 y nunca se afirma una métrica que un comando comprometido no haya producido.
- Los adjuntos no se ejecutan ni se abren con aplicaciones externas; solo se extrae texto
  de PDF y se ignoran imágenes.

## Alternativas consideradas

- **Confiar en el prompt del sistema**: no resiste una inyección ni es verificable.
- **Filtrar solo a la salida**: evita fugas, pero deja que el modelo procese texto oculto y
  que un correo inyectado llegue al auto-envío.
- **Servicio externo de antispam/phishing**: añade dependencia de red y de cuentas,
  contrario al requisito local-first y a la ausencia de claves obligatorias.
- **Aprender spam con Bayes**: descartado en el alcance v0.1.0; el plan exige señales
  deterministas y reproducibles en CI.
- **Eliminar los correos sospechosos**: pierde evidencia y puede descartar un paciente real;
  la cuarentena con liberación auditada es más segura.

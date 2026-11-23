# ADR 0004 — Adaptadores de canal de correo

## Contexto

El agente debe funcionar sin cuentas ni claves (simulador), contra un servidor
local reproducible en CI (GreenMail) y contra un IMAP/SMTP genérico real. Los
tres transportes tienen distinta semántica de UID, carpetas, autenticación y
errores, pero la lógica del agente no debe cambiar. Además, las credenciales
reales no pueden terminar en SQLite ni en logs.

## Decisión

- Dos puertos pequeños en `application/ports/mail.py`: `MailboxPort` (leer,
  marcar, mover, observar) y `SenderPort` (enviar). Un suite de contrato común
  (`tests/contract`) se ejecuta contra memoria, simulador e IMAP/SMTP.
- `InMemoryMailbox` para pruebas unitarias; `SimulatorMailbox` y
  `SimulatorSender` sobre SQLite con carpetas, UIDs persistentes y un evento en
  proceso; `ImapMailbox`/`SmtpSender` con TLS obligatorio, `IDLE` o polling,
  reconexión con backoff y `MOVE` o `COPY` + `EXPUNGE`.
- La ingesta vive en `application/services/ingestion.py` y el bucle en
  `adapters/mail/polling.py`. La deduplicación usa `(cuenta, carpeta,
  uidvalidity, uid)` y `Message-ID`; un fallo se reintenta y a la tercera vez se
  estaciona como `failed` con ticket humano.
- Las credenciales se resuelven en los adaptadores de secretos (variables de
  entorno → llavero); los adaptadores de correo solo reciben la contraseña o un
  proveedor de token. XOAUTH2 se alimenta con un comando externo.
- GreenMail se ejecuta con una imagen fijada por digest y un proyecto Compose
  propio (`agente-correo-clinica`), en puertos altos del bloque 23000.

## Consecuencias

- Un único suite prueba el comportamiento de los tres canales; cambiar de
  transporte no toca el grafo ni las políticas.
- El simulador y el pipeline comparten las mismas filas de `mail_messages`, así
  que la bandeja de la interfaz y el ingestion ven el mismo estado.
- El perfil local exige `--no-verify-certs` solo en loopback por el certificado
  autofirmado de GreenMail; el adaptador rechaza esa relajación en remoto.
- Los errores de red se reintentan con jitter; los de autenticación se cortan
  tras tres intentos para no bloquear al operador.
- Limitaciones asumidas: no se sincroniza la carpeta `Enviados` del servidor
  real, no hay flujo OAuth interactivo y el camino XOAUTH2 no se valida contra
  proveedores reales en CI.

## Alternativas consideradas

- Usar solo IMAP real: descartado porque el producto debe funcionar sin red ni
  cuentas.
- Un adaptador por proveedor (Gmail, Outlook): descartado por duplicación; el
  protocolo genérico cubre ambos con OAuth2/XOAUTH2 documentado.
- Leer el buzón con `imaplib` de la biblioteca estándar: descartado por la
  gestión manual de IDLE, MOVE y reconexión que ya resuelve `imapclient`.

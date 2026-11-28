# Canales de correo

El agente usa los mismos puertos (`MailboxPort`, `SenderPort`) para tres
transportes: el simulador integrado, GreenMail local y un servidor IMAP/SMTP
real. La lógica del agente no cambia entre ellos; lo que cambia es el adaptador.

## Simulador

- Buzones SQLite por cuenta; el buzón de la clínica es `sim`.
- Carpetas: `INBOX`, `Procesados`, `Cuarentena`, `Automaticos` y `Enviados`.
- UID por `(cuenta, carpeta)` persistido en `mail_sync_state`; `UIDVALIDITY = 1`.
- El envío escribe el mensaje en el buzón de la persona destinataria y en
  `Enviados` de la clínica; el visor `simulador` de la interfaz lee esos datos.
- `clinic-mail watch --account sim` y `clinic-mail process --account sim`
  procesan los mensajes nuevos sin depender de Internet.
- Al reproducir un escenario del corpus desde el simulador, su línea de tiempo
  se comprime de forma determinista en los 20 minutos previos al reloj de demo
  fijo: la bandeja muestra horas variadas y en orden sin mover ese reloj.

## GreenMail local

`compose.dev.yml` levanta `greenmail/standalone:2.1.15` fijado por digest:

| Puerto del host | Servicio |
|---|---|
| 23025 | SMTP (plano, solo pruebas locales) |
| 23143 | IMAP (plano, solo pruebas locales) |
| 23465 | SMTPS |
| 23993 | IMAPS |
| 23080 | API de administración |

Usuarios de demostración: el login IMAP es `citas` (correo
`citas@ceibo-dental.example`) con contraseña `citas-secret`, y `paciente1..3`
(correos `paciente1..3@paciente.example`). GreenMail autentica por el login, no
por la dirección completa. La contraseña `citas-secret` es pública y
**exclusivamente de demostración**. El certificado de GreenMail es autofirmado:
el perfil local usa `--no-verify-certs` con `127.0.0.1`; el adaptador rechaza
desactivar la verificación contra un host remoto.

```bash
scripts/demo-greenmail.sh          # levanta, envía A01/A05/H01, procesa y muestra el resultado
scripts/demo-greenmail.sh --stop   # elimina los contenedores y el volumen del proyecto
```

En PowerShell: `scripts/demo-greenmail.ps1` y `scripts/demo-greenmail.ps1 -Stop`.

## IMAP/SMTP real

Se habilita con `CLINIC_MAIL_REAL_ENABLED=true`; una cuenta de host remoto
también necesita ese flag. Las cuentas se crean con:

```bash
clinic-mail mail accounts add --id imap-local --kind imap --host 127.0.0.1 \
  --imap-port 23993 --smtp-port 23465 --security ssl --no-verify-certs \
  --user citas
```

Reglas de seguridad:

- TLS obligatorio: `ssl` (TLS implícito) o `starttls`; TLS mínimo 1.2 y
  verificación de certificado activada.
- `security=none` o `verify_certs=false` solo se aceptan en loopback o con
  `CLINIC_MAIL_ALLOW_INSECURE=true`; nunca por defecto.
- Carpetas de trabajo: `INBOX`, `Procesados`, `Cuarentena`, `Automaticos`.
- Con `IDLE` se usa `idle_check` y `idle_done` (reemisión cada 540 s); sin
  `IDLE` se consulta con `CLINIC_POLL_INTERVAL_S`.
- Errores de red: reconexión con espera exponencial (1, 2, 4… s) más jitter y
  un máximo de `CLINIC_POLL_BACKOFF_MAX_S`. Un fallo de autenticación no se
  reintenta más de tres veces.
- `MOVE` si está disponible; si no, `COPY` + `\Deleted` + `EXPUNGE` (o
  `UID EXPUNGE` cuando el servidor anuncia `UIDPLUS`).
- Un cambio de `UIDVALIDITY` reinicia el cursor y la deduplicación por
  `Message-ID` evita volver a procesar el mismo correo.
- Los mensajes mayores que `CLINIC_MAX_MESSAGE_BYTES` se marcan como
  `\Oversized`, se archivan y no se descargan completos.

### Credenciales

Las contraseñas se leen primero de `CLINIC_MAIL_IMAP_PASSWORD` /
`CLINIC_MAIL_SMTP_PASSWORD` y después del llavero del sistema
(`agente-correo-clinica`, `<cuenta>:imap|smtp`). Nunca se escriben en SQLite ni
en archivos de configuración, y la API/UI no las devuelve.

### XOAUTH2

`CLINIC_MAIL_OAUTH_TOKEN_COMMAND` ejecuta un comando externo (sin shell, 20 s)
cuyo stdout es el token de acceso; el adaptador construye el payload SASL
XOAUTH2. Este camino es **experimental**: no se ha probado contra cuentas
reales de Google o Microsoft.

## Gmail

- IMAP: `imap.gmail.com:993` con TLS implícito.
- SMTP: `smtp.gmail.com:465` (TLS implícito) o `:587` (STARTTLS).
- OAuth 2.0 / XOAUTH2 está soportado.
- Camino más simple: contraseña de aplicación con verificación en dos pasos.
  Google ya no recomienda las contraseñas de aplicación y las considera
  innecesarias en la mayoría de los casos, pero siguen funcionando para IMAP.
- Referencias: <https://developers.google.com/workspace/gmail/imap/imap-smtp> y
  <https://support.google.com/mail/answer/7126229>.

## Outlook y Microsoft 365

- La autenticación básica (incluidas las contraseñas de aplicación) está
  retirada para Outlook.com y Microsoft 365; solo funciona OAuth2.
- Scopes: `https://outlook.office.com/IMAP.AccessAsUser.All` y
  `https://outlook.office.com/SMTP.Send`.
- IMAP: `outlook.office365.com:993` (TLS implícito); SMTP:
  `smtp.office365.com:587` (STARTTLS).
- El token se obtiene con `CLINIC_MAIL_OAUTH_TOKEN_COMMAND` (por ejemplo, una
  aplicación Entra registrada por el usuario y `msal` fuera del producto).
- Referencia:
  <https://learn.microsoft.com/en-us/exchange/client-developer/legacy-protocols/how-to-authenticate-an-imap-pop-smtp-application-by-using-oauth>
- Estado: **experimental**, no validado en CI contra una cuenta real.

## Seguridad y limitaciones

- Los secretos nunca se registran en logs, trazas ni auditoría.
- Las cuentas reales no se validan en CI; las pruebas de integración usan el
  simulador y, con Docker, GreenMail.
- GreenMail no implementa STARTTLS: el perfil local usa TLS implícito.
- No hay flujo OAuth interactivo dentro de la aplicación (ver `docs/adr/0004`).
- La carpeta `Enviados` del servidor real no se sincroniza como origen de
  ingesta; el agente solo lee `INBOX`.

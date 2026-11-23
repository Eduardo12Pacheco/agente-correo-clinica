# Diagnóstico y problemas frecuentes

> Clínica ficticia con datos sintéticos — demostración de portafolio.

Antes de nada, ejecuta el chequeo integrado:

```bash
clinic-mail doctor
```

`doctor` valida Python, SQLite (FTS5 y extensiones cargables), permisos del directorio de datos,
migraciones, índice de conocimiento, puertos, llavero y estado de Ollama. Devuelve `0` si todo
está bien, `1` ante un fallo general y `3` cuando falta un requisito del entorno. Con `--offline`
omite la comprobación de red y del modelo.

## El modelo no responde

**Síntoma**: el banner de la consola muestra «Modelo no disponible» o `doctor` marca Ollama en
rojo.

1. Comprueba que el contenedor compartido esté en marcha:

   ```bash
   docker start ollama-agentes
   curl -s http://127.0.0.1:11500/api/tags
   ```

2. Ajusta la URL si usas el contenedor de desarrollo en otro puerto:

   ```bash
   export CLINIC_OLLAMA_URL=http://127.0.0.1:11500
   clinic-mail doctor
   ```

3. En el compose del producto, el servicio se llama `ollama` y la app ya recibe
   `CLINIC_OLLAMA_URL=http://ollama:11434`; no cambies solo el nombre de la variable.

## Falta el modelo

**Síntoma**: `doctor` reporta «modelo no descargado».

```bash
docker exec ollama-agentes ollama pull qwen2.5:7b-instruct
docker exec ollama-agentes ollama pull bge-m3
```

El tag y el proveedor son configuración (`CLINIC_LLM_MODEL`, `CLINIC_EMBED_MODEL`), no
constantes. Puedes usar otro modelo compatible con herramientas; los resultados de evaluación
publicados corresponden a `qwen2.5:7b-instruct`.

## El puerto ya está ocupado

**Síntoma**: `serve` termina con `Address already in use`.

```bash
ss -ltnp | grep ':23000'
```

Cierra el proceso que ocupa el puerto o arranca en otro:

```bash
clinic-mail serve --port 23050
```

Los puertos del bloque de este repositorio son 23000–23099; no uses los de las otras
aplicaciones de la suite.

## `sqlite-vec` no está disponible

**Síntoma**: `doctor` muestra el índice vectorial como `brute-force` o avisa que la extensión no
se pudo cargar.

El producto sigue funcionando: el adaptador en Python puro calcula similitud coseno sobre los
`float32` guardados en SQLite y pasa los mismos contratos. Si quieres la extensión, verifica que
el Python tenga extensiones cargables:

```bash
uv run python -c "import sqlite3, sqlite_vec; c=sqlite3.connect(':memory:'); c.enable_load_extension(True); sqlite_vec.load(c); print('ok')"
```

En macOS, un Python sin `enable_load_extension` es la causa habitual; el respaldo es aceptable y
se registra en el diagnóstico. No muevas `vec0.so`/`vec0.dylib` de su paquete: la ruta se deriva
de `__file__`.

## El llavero no está disponible

**Síntoma**: al guardar la contraseña de una cuenta desde Ajustes aparece «Llavero no
disponible» y el campo queda vacío.

Es el comportamiento esperado en servidores sin sesión gráfica o en CI. Usa variables de
entorno para las credenciales (`CLINIC_MAIL_IMAP_PASSWORD`, `CLINIC_MAIL_SMTP_PASSWORD`) o
configura un llavero de escritorio. La aplicación nunca escribe secretos en SQLite ni en
archivos de configuración.

## `serve` pide la contraseña de administrador

**Síntoma**: en una terminal no interactiva `serve` sale con código 3.

La primera vez hace falta crear el administrador. Define `CLINIC_ADMIN_PASSWORD` (8 caracteres o
más) o ejecuta `clinic-mail seed --demo-users` en una terminal interactiva. En Docker el
`docker-compose.yml` ya encadena `seed --demo-users --password-env CLINIC_ADMIN_PASSWORD` antes
de `serve`; revisa que `.env` exista y tenga esa variable.

## Fallo de autenticación IMAP/SMTP

**Síntoma**: la cuenta aparece como `auth_failed` y deja de reintentar tras tres intentos.

- GreenMail acepta el login corto (`citas`, no la dirección completa) y la contraseña de
  demostración `citas-secret`.
- Gmail requiere contraseña de aplicación con verificación en dos pasos, o XOAUTH2.
- Outlook.com y Microsoft 365 ya no aceptan autenticación básica; solo OAuth2 mediante
  `CLINIC_MAIL_OAUTH_TOKEN_COMMAND` (camino experimental).
- Revisa que `CLINIC_MAIL_REAL_ENABLED=true` y que el certificado sea válido; desactivar la
  verificación solo se permite en loopback o con `CLINIC_MAIL_ALLOW_INSECURE=true`.

Detalle de configuración en [CHANNELS.md](CHANNELS.md).

## Windows SmartScreen y macOS Gatekeeper

Los binarios no están firmados (el proyecto es una demo de portafolio).

- Windows: SmartScreen puede pedir confirmación la primera vez; usa «Más información» →
  «Ejecutar de todas formas», o descarga el `.zip`, verifica `SHA256SUMS` y ejecuta desde una
  carpeta de usuario.
- macOS: si el sistema bloquea el binario descargado, retira la cuarentena del bundle:

  ```bash
  xattr -d com.apple.quarantine clinic-mail
  ```

## La interfaz no aparece tras `serve`

La SPA se construye en `src/clinic_email_agent/web/static/`. En un checkout de código fuente
puede no existir todavía:

```bash
pnpm -C ui install --frozen-lockfile
clinic-mail ui build
```

Los instaladores y los bundles ya incluyen la interfaz. Si falta, `serve` muestra un mensaje
claro en lugar de una página vacía.

## Un correo quedó en `failed`

Un mensaje que falla tres veces se estaciona como `failed` y genera un ticket para una persona;
nunca se pierde. Revisa la traza del hilo en **Trazas** o con `clinic-mail audit tail`, corrige la
causa y vuelve a procesarlo desde la carpeta de entrada.

## La cadena de auditoría aparece alterada

`clinic-mail audit verify` devuelve el primer `seq` inconsistente y sale con código 1. La tabla
tiene triggers que impiden `UPDATE`/`DELETE`, así que una alteración implica modificación
externa del archivo SQLite. Conserva el archivo como evidencia, restaura una copia de seguridad y
no continues operando sobre una base manipulada; los payloads de auditoría no contienen P1–P3.

## Los tests de Docker se omiten

Por diseño, los tests marcados `docker` requieren `CLINIC_RUN_DOCKER_TESTS=1` y Docker
disponible:

```bash
CLINIC_RUN_DOCKER_TESTS=1 uv run pytest -m docker -q
```

Sin esa variable se omiten para que la suite local no dependa de contenedores.

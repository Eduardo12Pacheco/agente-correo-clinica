# Empaquetado y distribución

`agente-correo-clinica` se distribuye como rueda de Python, binarios
autocontenidos (PyInstaller `onedir`) y un paquete Docker Compose. Todo el
producto se sirve con un solo proceso: `clinic-mail serve` publica la API
`/api/v1`, SSE y la consola web compilada. Ningún paso requiere la nube ni una
clave de API; los modelos de Ollama se descargan aparte.

## 1. Rueda y sdist

La UI debe estar compilada antes de construir la rueda; `hatchling` la incluye
como artefacto y fuerza `corpus/` y `evals/` dentro de
`clinic_email_agent/sample_data/`.

```bash
pnpm -C ui install --frozen-lockfile
pnpm -C ui build
uv build
uv tool install --force dist/*.whl
clinic-mail version
```

La rueda contiene la UI (`web/static/index.html`), la base de conocimiento
(`sample_data/kb`), las migraciones Alembic, `sample_data/corpus` y
`sample_data/evals`. Para verificar:

```bash
unzip -l dist/*.whl | grep -E 'web/static/index.html|sample_data/corpus|migrations/versions'
```

También se publica el sdist. `uv tool install <url-de-la-rueda>` es la vía
recomendada para desarrolladores.

## 2. Binarios PyInstaller

`packaging/clinic-mail.spec` construye `dist/clinic-mail/` con el ejecutable
`clinic-mail` (o `clinic-mail.exe`) y la carpeta `_internal/`. La especificación
recolecta submódulos de Uvicorn, LangGraph y LangChain-Ollama, las librerías
dinámicas de `sqlite-vec`, los metadatos de distribución y los datos que una
instalación editable no ve (`corpus`, `evals`, UI, KB y migraciones).

```bash
uv sync --extra openai --group packaging
pnpm -C ui install --frozen-lockfile && pnpm -C ui build
uv run pyinstaller packaging/clinic-mail.spec --noconfirm
scripts/smoke_bundle.sh dist/clinic-mail
```

El humo usa un `CLINIC_HOME` temporal y comprueba: `version`, `doctor --offline
--json` (índice vectorial `sqlite-vec`; `brute-force` se acepta solo en macOS y
se registra), `seed`, `corpus verify`, `eval --model fake --only SC-001
--no-gate`, `chat --model fake --script tests/fixtures/smoke.txt` y un `serve`
real con `curl` a `/api/v1/health` y `/`. Windows usa el gemelo
`scripts/smoke_bundle.ps1`.

Archivos de release: `clinic-mail-<ver>-windows-x64.zip`,
`clinic-mail-<ver>-linux-x64.tar.gz`, `clinic-mail-<ver>-macos-arm64.tar.gz`.

**Estado de verificación (2026-11-23, T24):** Linux x64 se reconstruyó desde un
clon limpio en la versión `0.1.0` y volvió a pasar el humo completo (152 MB de
bundle, 64 MB el `.tar.gz`); `version` imprime `clinic-mail 0.1.0`. Los bundles
de Windows x64 y macOS arm64 quedan `unverified (no runner)` porque los runners
de GitHub están bloqueados por la facturación de la cuenta. La matriz de CI los
reconstruye y ejecuta el humo en cuanto la cuenta vuelva a estar operativa. El
humo de un escenario usa `--no-gate` a propósito: las puertas de D43 exigen el
conjunto completo de 60 escenarios y ≥ 8 auto-envíos, por lo que ejecutar
`--only SC-001` con puertas fallaría por diseño; el humo comprueba que el
escenario empaquetado se ejecuta (`1/1`) y que los datos están presentes.

## 3. Instaladores

### Linux y macOS

```bash
curl -fsSL https://github.com/Eduardo12Pacheco/agente-correo-clinica/releases/latest/download/install.sh | bash
install.sh --check
install.sh --version 0.1.0 --base-url http://127.0.0.1:23092 --yes
install.sh --uninstall
```

`install.sh` detecta `uname -s` y `uname -m`, descarga el archivo y
`SHA256SUMS`, verifica el SHA-256, extrae en
`${XDG_DATA_HOME:-$HOME/.local/share}/agente-correo-clinica/<ver>`, actualiza el
enlace `current` y crea `~/.local/bin/clinic-mail`. Es idempotente: repetir la
misma versión imprime `already installed` y termina con código 0. Un checksum
incorrecto termina con código 1 y no instala nada. `--yes` existe para scripts;
el instalador nunca pregunta.

`scripts/serve_release_dir.py --directory <dir> --port 23092` sirve un
directorio local para probar el instalador sin red; es el mismo mecanismo que
usa `tests/e2e/test_installer_local.py`.

**Verificación T24 (2026-11-23):** desde un clon limpio y con un `HOME`
temporal, `install.sh --check` pasó, la instalación real de
`clinic-mail-0.1.0-linux-x64.tar.gz` desde el servidor local dejó el lanzador en
`clinic-mail 0.1.0`, la segunda ejecución respondió `already installed` y
`--uninstall` eliminó lanzador y directorio. Los permisos de ejecución de
`packaging/install.sh` y `scripts/smoke_bundle.sh` se corrigieron para que las
órdenes de esta guía funcionen en un clon recién descargado.

### Windows

```powershell
irm https://github.com/Eduardo12Pacheco/agente-correo-clinica/releases/latest/download/install.ps1 | iex
.\install.ps1 -Check
.\install.ps1 -Version 0.1.0 -BaseUrl http://127.0.0.1:23092 -Yes
.\install.ps1 -Uninstall
```

Instala en `%LOCALAPPDATA%\agente-correo-clinica\<ver>`, crea el shim
`bin\clinic-mail.cmd` y agrega esa carpeta al `PATH` del usuario. No requiere
administrador. `-Check` no modifica nada.

## 4. Docker Compose

El paquete incluye `Dockerfile`, `docker-compose.yml`, `compose.gpu.yml`,
`.env.example` y la rueda en `wheel/`.

```bash
cp .env.example .env      # defina CLINIC_ADMIN_PASSWORD (8+ caracteres)
mkdir -p wheel && cp dist/*.whl wheel/
docker compose build app
docker compose up -d app ollama
docker compose exec ollama ollama pull qwen2.5:7b-instruct
docker compose exec ollama ollama pull bge-m3
# consola: http://127.0.0.1:23000
```

Servicios y puertos (solo `127.0.0.1`):

| Servicio | Puerto host | Notas |
|---|---|---|
| `app` | 23000 | API + SSE + UI, `CLINIC_HOME=/data` |
| `ollama` | 23011 | contenedor 11434, volumen `ollama-agente-correo` |
| `greenmail` | 23025 / 23143 / 23465 / 23993 / 23080 | perfil `demo` |

`compose.gpu.yml` agrega la reserva de GPU NVIDIA al servicio `ollama`.

```bash
docker compose -f docker-compose.yml config -q
docker compose -f docker-compose.yml -f compose.gpu.yml config -q
docker compose down -v
```

El proyecto Compose siempre se llama `agente-correo-clinica` para no chocar con
los otros repositorios de la ronda.

## 5. CI y releases

`.github/workflows/ci.yml` ejecuta: lint/tipos/import-linter, tests en
`ubuntu-24.04`, `windows-2025` y `macos-15`, UI con Vitest y Playwright + axe,
tests Docker con GreenMail, evaluación con el modelo falso y seguridad
(`pip-audit`, `pnpm audit --prod`, gitleaks). El job `bundle` construye la rueda
en Linux y los tres binarios en su runner, ejecuta el humo y sube artefactos
(7 días).

`.github/workflows/release.yml` se dispara con tags `v*` y también manualmente
(`workflow_dispatch` con `tag` y `dry_run`). El job `release` descarga los
artefactos, genera `SHA256SUMS` y las notas con `scripts/changelog.py`, y crea
la release con `GITHUB_TOKEN`. El job `verify-assets` comprueba los instaladores
contra la release publicada.

```bash
gh workflow view release.yml
gh workflow run release.yml -f tag=v0.1.0 -f dry_run=true
```

**Estado de CI (2026-11-23, T24):** el run 45154431035 (push de
`chore(release): prepare v0.1.0`) volvió a fallar en 13 s con los once jobs en 0
pasos y la anotación de GitHub «The job was not started because recent account
payments have failed or your spending limit needs to be increased». Los runs
anteriores 45147997551 y 45152124358 muestran el mismo bloqueo.
`CI blocked by billing; verified locally`: lint, tipos, tests en Linux, UI
(vitest y Playwright), evaluación, seguridad, Docker/GreenMail, rueda, bundle
Linux, instalador y Compose se ejecutaron a mano desde un clon limpio con los
resultados del Log de T24. La versión `0.1.0` y el `CHANGELOG.md` están
preparados, pero **no se creó el tag ni la release**.
`PENDING (external): CI green on all three OS + tag v0.1.0 + nine release
assets` (incluye los bundles de Windows x64 y macOS arm64, no verificables sin
runner).

## 6. Verificación local reproducible

```bash
uv build
uv tool install --force dist/*.whl && clinic-mail version
uv run pytest -m e2e tests/e2e/test_installer_local.py -q
uv run pytest tests/unit/test_changelog.py tests/architecture/test_third_party_doc.py -q
bash -n packaging/install.sh && shellcheck packaging/install.sh scripts/*.sh
actionlint .github/workflows/*.yml
```

Los instaladores y `uv tool install` de las pruebas usan `HOME`, `XDG_DATA_HOME`,
`UV_TOOL_DIR` y `UV_TOOL_BIN_DIR` temporales: nunca tocan el perfil real del
usuario ni `~/.local/bin`.

### Capturas y GIF

Los medios de la documentación se regeneran aparte del e2e por defecto:

```bash
pnpm --dir ui e2e      # claro/oscuro + regresión visual, sin tocar archivos versionados
pnpm --dir ui capture  # capturas y GIF (proyecto chromium-capture, opt-in)
```

`capture` escribe `docs/assets/screenshots/<pantalla>-<tema>.png` (11 pantallas ×
2 temas) y `docs/assets/demo.gif`; el e2e por defecto ejecuta los proyectos
`chromium-light`, `chromium-dark` y `chromium` (regresión visual con las
baselines de Linux), de modo que una corrida completa termina con
`git status --porcelain` vacío. CI ejecuta únicamente el e2e por defecto.

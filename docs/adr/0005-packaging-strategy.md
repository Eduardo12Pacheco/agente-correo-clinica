# ADR 0005 — Estrategia de empaquetado y distribución

## Contexto

El producto debe usarse de cinco maneras (SDK, CLI, API/UI, binarios e
instaladores) sin depender de la nube y sin claves obligatorias. El ejecutor y
los usuarios finales trabajan en Linux, Windows y macOS; el entorno de
referencia tiene Python 3.12, `uv`, `pnpm` y Docker, pero no se puede asumir que
el usuario final tenga Python instalado. Además, la UI debe viajar dentro del
mismo proceso que sirve la API para que `clinic-mail serve` sea el producto
completo.

## Decisión

- **Rueda y sdist** con `hatchling` y `uv build`. La UI compilada se inyecta en
  `src/clinic_email_agent/web/static/` antes del build y se declara como
  artefacto de la rueda; `corpus/` y `evals/` se fuerzan dentro de
  `sample_data/` para que `corpus verify` y `eval` funcionen desde una
  instalación limpia.
- **PyInstaller onedir** por plataforma (`windows-x64`, `linux-x64`,
  `macos-arm64`), con `packaging/clinic-mail.spec`. Se recolectan submódulos de
  LangGraph, LangChain, Uvicorn y los backends de `sqlite-vec`, más los datos
  de la UI, la base de conocimiento, el corpus, las evaluaciones y las
  migraciones. Un script de humo ejecuta `version`, `doctor --offline`,
  `seed`, `corpus verify`, `eval --only SC-001`, `chat` y un `serve` real con
  `curl`; cualquier dato faltante rompe el humo.
- **Instaladores sin privilegios**: `install.sh` e `install.ps1` detectan
  SO/arquitectura, descargan el archivo correcto desde una release, verifican
  `SHA256SUMS`, instalan en el directorio de usuario, crean el lanzador y son
  idempotentes. `--check`/`-Check` solo comprueba requisitos y
  `--uninstall`/`-Uninstall` revierte todo.
- **Docker Compose** con `name: agente-correo-clinica`: `app` (imagen
  `python:3.12-slim` + rueda), `ollama` y `greenmail` en el perfil `demo`, en
  los puertos altos del bloque 23000 documentados en el plan.
- **CI** con matriz Linux/Windows/macOS para lint, tipos, tests y bundles; UI,
  Docker y evaluación en Linux; seguridad con `pip-audit`, `pnpm audit` y
  gitleaks. La release se crea solo en tags `v*` con `GITHUB_TOKEN`.

## Consecuencias

- Un solo comando (`clinic-mail serve`) entrega API, SSE y consola web.
- Los binarios pesan más que la rueda, pero no requieren Python ni permisos de
  administrador; los modelos de Ollama se descargan aparte y nunca se versionan.
- El build de PyInstaller es sensible a imports dinámicos; el script de humo y
  la matriz de CI son la red de seguridad. Cualquier import faltante se agrega a
  `hiddenimports` y se registra en el Log.
- Las releases dependen de GitHub Actions; si la cuenta está bloqueada por
  facturación, el pipeline se verifica localmente y la release queda pendiente
  para la tarea final.

## Alternativas consideradas

- **Solo rueda + `uv tool install`**: sencillo, pero exige Python en la máquina
  del usuario y no cumple el contrato de binarios independientes.
- **PyInstaller `onefile`**: un único archivo atractivo, pero extrae todo en
  cada arranque, complica el acceso a `sqlite-vec` y aumenta el tiempo de
  inicio; `onedir` es más predecible.
- **Nuitka o cx_Freeze**: menor madurez de hooks para LangGraph y `sqlite-vec`
  en las tres plataformas frente a PyInstaller 6.22.
- **Imagen Docker única con UI y Ollama**: más simple, pero obliga a GPU/CPU
  compartidas y a descargar modelos dentro de la imagen; se prefieren servicios
  separados y un perfil `demo` opcional.

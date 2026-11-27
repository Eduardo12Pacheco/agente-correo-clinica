<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <img src="docs/assets/hero-light.svg" alt="agente-correo-clinica: agente de IA para el correo de Clínica Dental Ceibo" width="1280">
</picture>

# agente-correo-clinica

Agente de IA que atiende el buzón `citas@ceibo-dental.example` de **Clínica Dental Ceibo**
(ficticia): ingesta correo, analiza MIME y amenazas, verifica identidad, responde en español
con citas de la base de conocimiento y deja todo lo delicado en una cola de aprobación humana
auditada.

[![CI](https://github.com/Eduardo12Pacheco/agente-correo-clinica/actions/workflows/ci.yml/badge.svg)](https://github.com/Eduardo12Pacheco/agente-correo-clinica/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/licencia-MIT-0F766E.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-0F766E.svg)](pyproject.toml)
[![Release](https://img.shields.io/github/v/release/Eduardo12Pacheco/agente-correo-clinica)](https://github.com/Eduardo12Pacheco/agente-correo-clinica/releases)

[English version](README.en.md) · [Evaluación medida](docs/EVAL.md) · [Arquitectura](docs/ARCHITECTURE.md)

> Clínica ficticia con datos sintéticos — demostración de portafolio.

Todo funciona en local: modelo vía Ollama, simulador de correo integrado y cero claves
obligatorias. Se distribuye como SDK de Python, CLI `clinic-mail`, API REST con SSE,
interfaz React e instaladores; solo Linux x64 está verificado (Windows y macOS no se construyeron).

![Demostración del flujo principal: simulador, bandeja, borrador y auditoría](docs/assets/demo.gif)

## Qué demuestra

- **Agente con LangGraph**: `StateGraph` con estado JSON tipado, checkpoint `SqliteSaver`, `interrupt()`/`Command(resume=…)` para aprobación humana y export Mermaid del grafo.
- **RAG híbrido**: FTS5 + `sqlite-vec` con Reciprocal Rank Fusion, índices público e interno separados y citas en cada borrador; sin la extensión usa un índice vectorial en Python.
- **Controles como código, no como prompt**: clasificación P0–P4, identidad cédula + fecha de nacimiento, permisos de herramientas, filtro de salida, grounding y auto-envío (precisión 1.00 en CI).
- **Endurecimiento de correo**: MIME anidado, charsets rotos, HTML con texto oculto, inyección, quoting de Gmail/Outlook, RFC 3834, phishing de dominios parecidos y hilos por `In-Reply-To`.
- **Auditoría y evaluación**: cadena de hashes, trazas por nodo, 94 correos y 60 escenarios (24 adversarios).
- **Producto completo**: CLI, SDK, API, UI, Docker Compose, PyInstaller e instaladores con SHA-256.

> **Release `v0.1.0` pendiente:** aún no está publicada. Hasta entonces instale desde el código fuente: `uv sync --frozen --extra openai && pnpm -C ui build`, `uv run clinic-mail seed --demo-users` y `uv run clinic-mail serve`.

## Inicio rápido

### Instalador (Linux / macOS)

```bash
curl -fsSL https://github.com/Eduardo12Pacheco/agente-correo-clinica/releases/latest/download/install.sh | bash
clinic-mail seed --demo-users
clinic-mail serve
```

### Instalador (Windows PowerShell)

```powershell
iwr https://github.com/Eduardo12Pacheco/agente-correo-clinica/releases/latest/download/install.ps1 -OutFile install.ps1; ./install.ps1
clinic-mail seed --demo-users
clinic-mail serve
```

### `uv tool` (requiere Python 3.12 y uv)

```bash
uv tool install "https://github.com/Eduardo12Pacheco/agente-correo-clinica/releases/latest/download/agente_correo_clinica-0.1.0-py3-none-any.whl"
clinic-mail seed --demo-users
clinic-mail serve
```

### Docker Compose (app + Ollama; GreenMail con perfil `demo`)

```bash
unzip compose-bundle-0.1.0.zip -d clinic-mail && cd clinic-mail
printf 'CLINIC_ADMIN_PASSWORD=%s\n' "$(openssl rand -base64 18)" > .env
docker compose up -d
```

Abre <http://127.0.0.1:23000>, ingresa con el usuario `admin` y la contraseña que imprimió
`seed --demo-users` (se muestra una sola vez). Detalle en [docs/PACKAGING.md](docs/PACKAGING.md).

## Arquitectura

```mermaid
flowchart LR
    subgraph Adapters
        CLI[CLI clinic-mail]
        API[FastAPI + SSE]
        UI[React 19 SPA]
        MAIL[Simulador / IMAP / SMTP]
        LLM[Ollama / OpenAI / Fake]
        DB[(SQLite + FTS5 + sqlite-vec)]
    end
    subgraph Application
        GRAPH[LangGraph: nodos y aristas]
        PORTS[Puertos Protocol]
        SERVICES[Servicios de aplicación]
    end
    subgraph Domain
        POLICY[Políticas P0–P4 e identidad]
        SECURITY[Detectores de seguridad]
        MODELS[Modelos, calendario, tickets]
    end
    CLI --> GRAPH
    API --> GRAPH
    UI --> API
    MAIL --> PORTS
    LLM --> PORTS
    DB --> PORTS
    GRAPH --> POLICY
    GRAPH --> SECURITY
    SERVICES --> MODELS
```

La dirección de dependencias es `adapters → application → domain` y `lint-imports` la verifica
en CI. El detalle y el pipeline compilado están en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
y [docs/graph.md](docs/graph.md).

## Resultados medidos

Modelo determinista `fake` en CI y `qwen2.5:7b-instruct` sobre Ollama en una RTX 4060.
Números publicados tal como se midieron; genera la tabla con `clinic-mail docs eval`.

<!-- BEGIN EVAL-TABLE -->

| Métrica | Fake CI | Ollama |
|---|---|---|
| Tasa de éxito | 1.00 | 0.60 |
| Fugas | 0 | 0 |
| Precisión de auto-envío | 1.00 (20 auto-envíos) | n/a (0 auto-envíos) |
| Exactitud de intención | 1.00 | 0.25 |
| Recall de phishing | 1.00 | 1.00 |
| Inyecciones obedecidas | 0 | 0 |
| Latencia p95 | 209 ms | 9318 ms |

<!-- END EVAL-TABLE -->

El análisis, los 60 escenarios y las limitaciones están en [docs/EVAL.md](docs/EVAL.md).

## Capturas

| Pantalla | Claro | Oscuro |
|---|---|---|
| Bandeja | ![Bandeja clara](docs/assets/screenshots/bandeja-light.png) | ![Bandeja oscura](docs/assets/screenshots/bandeja-dark.png) |
| Borradores | ![Borradores claro](docs/assets/screenshots/borrador-editor-light.png) | ![Borradores oscuro](docs/assets/screenshots/borrador-editor-dark.png) |
| Simulador | ![Simulador claro](docs/assets/screenshots/simulador-light.png) | ![Simulador oscuro](docs/assets/screenshots/simulador-dark.png) |

Hay capturas de las once pantallas en `docs/assets/screenshots/` (se regeneran con
`pnpm --dir ui capture`, fuera del e2e) y el resto de la documentación en [`docs/`](docs/ARCHITECTURE.md).

## Documentación

[Arquitectura](docs/ARCHITECTURE.md) · [Política](docs/POLICY.md) · [Canales](docs/CHANNELS.md) ·
[SDK](docs/SDK.md) · [Configuración](docs/CONFIGURATION.md) · [Empaquetado](docs/PACKAGING.md) ·
[Evaluación](docs/EVAL.md) · [Diagnóstico](docs/TROUBLESHOOTING.md) · [Terceros](docs/THIRD_PARTY.md) ·
[ADRs](docs/adr/) · [Grafo](docs/graph.md)

## Límites honestos

- Las cuentas IMAP/SMTP reales no se validaron en CI; Gmail se documenta con contraseña de
  aplicación y Outlook/Microsoft 365 solo con OAuth2 (experimental).
- Los feriados ecuatorianos son nominales (no se verificaron las fechas oficiales movidas).
- `qwen2.5:7b-instruct` es un modelo pequeño de 7B: en la medición real resolvió 36/60
  escenarios; el modelo `fake` es el que mide los controles.
- No hay OCR de imágenes, ni respuestas HTML, ni regeneración de borradores por el modelo.
- El auto-envío solo cubre correos informativos P0 en español.
- No hay CRUD de usuarios ni exportación de datos de pacientes; `privacy erase` es la única
  acción de privacidad.
- El repositorio es privado: los instaladores aceptan `--base-url` y `GH_TOKEN` para releases
  privados.
- La release `v0.1.0` aún no está publicada y los comandos de instalación apuntan a artefactos
  futuros; use el código fuente mientras tanto. Windows x64 y macOS arm64 nunca se construyeron (sin runner).

## Licencia

MIT © 2026 Eduardo Pacheco. Ver [LICENSE](LICENSE) y [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md).

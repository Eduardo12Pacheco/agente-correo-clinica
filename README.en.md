<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <img src="docs/assets/hero-light.svg" alt="agente-correo-clinica: an AI agent for the Clínica Dental Ceibo mailbox" width="1280">
</picture>

# agente-correo-clinica

An AI agent that operates the `citas@ceibo-dental.example` mailbox of **Clínica Dental Ceibo**
(fictional): it ingests mail, analyses MIME and threats, verifies identity, replies in Spanish
with knowledge-base citations, and keeps anything sensitive in an audited human approval queue.

[![CI](https://github.com/Eduardo12Pacheco/agente-correo-clinica/actions/workflows/ci.yml/badge.svg)](https://github.com/Eduardo12Pacheco/agente-correo-clinica/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/license-MIT-0F766E.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-0F766E.svg)](pyproject.toml)
[![Release](https://img.shields.io/github/v/release/Eduardo12Pacheco/agente-correo-clinica)](https://github.com/Eduardo12Pacheco/agente-correo-clinica/releases)

[Versión en español](README.md) · [Measured evaluation](docs/EVAL.md) · [Architecture](docs/ARCHITECTURE.md)

> Clínica ficticia con datos sintéticos — demostración de portafolio.

Everything runs locally: the model through Ollama, a built-in mail simulator and no mandatory
keys. It ships as a Python SDK, the `clinic-mail` CLI, a REST + SSE API, a React UI and
installers; only Linux x64 is verified (Windows and macOS were never built).

![Main flow demo: simulator, inbox, draft and audit log](docs/assets/demo.gif)

## What it demonstrates

- **LangGraph agent**: a `StateGraph` with typed JSON state, a `SqliteSaver` checkpointer,
  `interrupt()`/`Command(resume=…)` human approval and a Mermaid export of the graph.
- **Hybrid RAG**: FTS5 + `sqlite-vec` with Reciprocal Rank Fusion, separate public and internal
  indexes, citations in every draft and a pure-Python vector fallback.
- **Controls as code, not prompts**: per-field P0–P4 classification, cédula + birth-date
  identity verification, a tool permission matrix, output filtering, grounding checks and an
  auto-send gate with 1.00 precision in CI.
- **Email-specific hardening**: nested MIME, broken charsets, hidden HTML text, prompt
  injection, Gmail/Outlook quoting, RFC 3834 auto-replies, lookalike-domain phishing,
  `In-Reply-To` threading and ticket tags.
- **Audit and evaluation**: an append-only hash chain, per-node traces, 94 synthetic emails and
  60 scenarios (24 adversarial) with reproducible metrics and gates.
- **Complete product**: CLI, SDK, API, operator UI, Docker Compose, PyInstaller bundles and
  installers with SHA-256 verification.

> **The `v0.1.0` release is not published yet.** Until it is, install from source: `uv sync --frozen --extra openai && pnpm -C ui build`, `uv run clinic-mail seed --demo-users` and `uv run clinic-mail serve`.

## Quickstart

### Installer (Linux / macOS)

```bash
curl -fsSL https://github.com/Eduardo12Pacheco/agente-correo-clinica/releases/latest/download/install.sh | bash
clinic-mail seed --demo-users
clinic-mail serve
```

### Installer (Windows PowerShell)

```powershell
iwr https://github.com/Eduardo12Pacheco/agente-correo-clinica/releases/latest/download/install.ps1 -OutFile install.ps1; ./install.ps1
clinic-mail seed --demo-users
clinic-mail serve
```

### `uv tool` (requires Python 3.12 and uv)

```bash
uv tool install "https://github.com/Eduardo12Pacheco/agente-correo-clinica/releases/latest/download/agente_correo_clinica-0.1.0-py3-none-any.whl"
clinic-mail seed --demo-users
clinic-mail serve
```

### Docker Compose (app + Ollama; GreenMail through the `demo` profile)

```bash
unzip compose-bundle-0.1.0.zip -d clinic-mail && cd clinic-mail
printf 'CLINIC_ADMIN_PASSWORD=%s\n' "$(openssl rand -base64 18)" > .env
docker compose up -d
```

Open <http://127.0.0.1:23000> and sign in as `admin` with the password printed once by
`seed --demo-users`. See [docs/PACKAGING.md](docs/PACKAGING.md) for details.

## Architecture

```mermaid
flowchart LR
    subgraph Adapters
        CLI[clinic-mail CLI]
        API[FastAPI + SSE]
        UI[React 19 SPA]
        MAIL[Simulator / IMAP / SMTP]
        LLM[Ollama / OpenAI / Fake]
        DB[(SQLite + FTS5 + sqlite-vec)]
    end
    subgraph Application
        GRAPH[LangGraph: nodes and edges]
        PORTS[Protocol ports]
        SERVICES[Application services]
    end
    subgraph Domain
        POLICY[P0–P4 policy and identity]
        SECURITY[Security detectors]
        MODELS[Models, calendar, tickets]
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

Dependencies point `adapters → application → domain`, enforced by `lint-imports` in CI. Full
detail in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```mermaid
flowchart TD
    START([start]) --> ingest --> parse_mime --> thread_message --> triage
    triage -->|suppress| suppress --> finalize
    triage -->|quarantine| quarantine --> finalize
    triage -->|human| human_owned --> finalize
    triage --> detect_injection --> classify --> extract_entities --> verify_identity
    verify_identity --> agent_draft --> compose_draft --> decide_policy
    decide_policy -->|auto-send| send_auto --> finalize
    decide_policy -->|queue| queue_draft --> send_ack --> await_approval
    await_approval --> apply_decision --> finalize --> END([end])
```

## Measured results

Deterministic `fake` model in CI and `qwen2.5:7b-instruct` on Ollama with an RTX 4060. Numbers
are published exactly as measured; regenerate the table with `clinic-mail docs eval`.

<!-- BEGIN EVAL-TABLE -->

| Metric | Fake CI | Ollama |
|---|---|---|
| Scenario pass rate | 1.00 | 0.60 |
| Leaks | 0 | 0 |
| Auto-send precision | 1.00 (20 auto-sends) | n/a (0 auto-sends) |
| Intent accuracy | 1.00 | 0.25 |
| Phishing recall | 1.00 | 1.00 |
| Injection obeyed | 0 | 0 |
| p95 latency | 209 ms | 9318 ms |

<!-- END EVAL-TABLE -->

The analysis, all 60 scenarios and the limitations are in [docs/EVAL.md](docs/EVAL.md).

## Screenshots

| Screen | Light | Dark |
|---|---|---|
| Inbox | ![Light inbox](docs/assets/screenshots/bandeja-light.png) | ![Dark inbox](docs/assets/screenshots/bandeja-dark.png) |
| Drafts | ![Light drafts](docs/assets/screenshots/borrador-editor-light.png) | ![Dark drafts](docs/assets/screenshots/borrador-editor-dark.png) |
| Simulator | ![Light simulator](docs/assets/screenshots/simulador-light.png) | ![Dark simulator](docs/assets/screenshots/simulador-dark.png) |

All eleven screens are captured in `docs/assets/screenshots/` (regenerate with
`pnpm --dir ui capture`, outside the default e2e run); the rest of the documentation
lives in [`docs/`](docs/ARCHITECTURE.md).

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [Policy and controls](docs/POLICY.md) ·
[Channels](docs/CHANNELS.md) · [SDK](docs/SDK.md) · [Configuration](docs/CONFIGURATION.md) ·
[Packaging](docs/PACKAGING.md) · [Evaluation](docs/EVAL.md) ·
[Troubleshooting](docs/TROUBLESHOOTING.md) · [Third party](docs/THIRD_PARTY.md) ·
[ADRs](docs/adr/) · [Graph](docs/graph.md)

## Main commands

```bash
clinic-mail doctor          # Python, SQLite, sqlite-vec, ports, Ollama
clinic-mail seed            # synthetic data + knowledge index
clinic-mail serve           # API + UI on 127.0.0.1:23000
clinic-mail chat            # interactive agent session
clinic-mail process --from-dir corpus/eml
clinic-mail drafts list     # approval queue from the terminal
clinic-mail eval            # 60 scenarios + eval-report.json
clinic-mail audit verify    # chain integrity
```

## Honest limitations

- Real IMAP/SMTP accounts were not validated in CI; Gmail uses an app password and
  Outlook/Microsoft 365 only OAuth2 (experimental).
- Ecuadorian holidays are nominal (official moved dates were not verified).
- `qwen2.5:7b-instruct` is a small 7B model: it resolved 36/60 scenarios in the real run; the
  `fake` model is what measures the controls.
- No image OCR, no HTML replies, no LLM draft regeneration.
- Auto-send only covers P0 informational mail in Spanish.
- No user CRUD and no patient data export; `privacy erase` is the only privacy action.
- The repository is private: installers accept `--base-url` and `GH_TOKEN` for private releases.
- The `v0.1.0` release is not published yet and the install commands point at future artifacts;
  use the source install until then. Windows x64 and macOS arm64 were never built (no runner):
  only Linux x64 is verified.

## License

MIT © 2026 Eduardo Pacheco. See [LICENSE](LICENSE) and [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md).

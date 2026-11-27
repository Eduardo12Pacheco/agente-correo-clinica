# Changelog

Todos los cambios relevantes de este proyecto se documentan en este archivo.

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y el proyecto
adhiere a [Versionado Semántico](https://semver.org/lang/es/).

## [Unreleased]

## [0.1.0] - 2026-11-23

Primera versión preparada del producto completo (SDK, CLI, API/SSE, consola web, Docker
Compose, binarios PyInstaller e instaladores). **No publicada:** el repositorio es privado y
el tag `v0.1.0` aún no se creó porque GitHub Actions está bloqueado por facturación; solo
Linux x64 se verificó localmente (Windows y macOS no se construyeron). Notas generadas con
`scripts/changelog.py`.

### Features

- **docs:** sync README evaluation tables from committed reports
- **install:** add installers with checksum verification
- **ui:** run evaluations from the Evaluacion screen
- **eval:** add eval CLI, API run endpoint and generated report
- **eval:** add scenario runner, metrics and the 60-scenario suite
- **ui:** replace pending placeholders with the T20 screens
- **ui:** add Ajustes model, auto-send, policies, data and about cards
- **ui:** add mail accounts card and write-only account drawer
- **ui:** add Evaluación dashboard with history chart
- **ui:** add Trazas list and node timeline
- **ui:** add Auditoría with chain status, filters and export
- **ui:** add Spanish strings for audit, traces, evaluation and settings
- **ui:** extend API contracts and shared accessibility primitives
- **api:** expose audit chain status and trace metadata
- **ui:** add Pacientes table, drawer and role-gated clinical tab
- **ui:** add draft editor with side-by-side diff and approval flows
- **ui:** add Borradores queue table with filters and SLA ordering
- **api:** expose draft queue metadata and flag near-term cancellations
- **ui:** add Simulador mail client, compose dialog and pipeline panel
- **ui:** add Bandeja thread list, conversation view and context pane
- **ui:** extend API contracts and SSE plumbing for inbox and simulator
- **api:** expose thread system events for the operator timeline
- **cli:** add ui build command
- **ui:** add app shell, API client, SSE hook and login
- **ui:** add component library with contrast and literal tests
- **ui:** scaffold Vite React project with design tokens and i18n
- **api:** add app factory, pipeline event wiring and serve command
- **api:** add accounts, settings, audit, traces, eval and kb routers
- **api:** add thread, draft and patient approval routers
- **api:** add auth, CSRF, problem errors, API schemas and SSE bus
- **mail:** add GreenMail compose, docker tests and channel docs
- **cli:** route mailbox processing through the account sender
- **cli:** add watch, mail account commands and process --since
- **mail:** add SMTP sender, XOAUTH2 and adapter factory
- **mail:** add TLS-enforcing IMAP adapter with IDLE and polling
- **mail:** add ingestion service, watcher and exponential backoff
- **mail:** add mailbox contract suite, in-memory and simulator mailbox
- **cli:** add graph, audit and doctor extensions
- **cli:** add chat, process and drafts commands
- **sdk:** add SLA refresh service, typed events and ClinicMailAgent facade
- **graph:** add pipeline state, nodes and conditional routing
- **graph:** add approval interrupt, draft service and diff revisions
- **mail:** add RFC 5322 message builder and simulator sender
- **llm:** add heuristic fake brain and Spanish reply rendering
- **ack:** add auto-acknowledgement service and rate limits
- **tools:** add tool registry, policy gate and implementations
- **mail:** add mail ports and guarded sender
- **tools:** add classified argument and result schemas for the 13 tools
- **rag:** add hybrid search scopes and the kb command
- **rag:** add sqlite-vec and brute-force indexes with incremental reindexing
- **rag:** add knowledge port, markdown chunker and RRF fusion
- **observability:** add redacting structured logging and doctor command
- **llm:** add scripted fake chat model and embedding adapters
- **llm:** add chat model port, LangChain bridge, Ollama and OpenAI adapters
- **config:** add settings model and generated configuration doc
- **corpus:** add bulk, phishing, injection and identity-attack emails
- **corpus:** add core corpus emails A-F with labels
- **corpus:** add deterministic RFC 5322 builder and personas
- **kb:** add internal protocol, PDF generator and seed command
- **kb:** add public knowledge base documents
- **seed:** add deterministic synthetic clinic data and anchors
- **domain:** add schedule slot generator
- **privacy:** add erasure, rate limiting and ticket services
- **audit:** add hash-chained audit log and tracing service
- **persistence:** add repositories, tickets and idempotency guards
- **persistence:** add SQLAlchemy models, migrations and checkpointer
- **domain:** add deterministic threading and atomic raw store
- **mime:** add attachment handling and the ParsedEmail builder
- **mime:** add PDF text extraction and message test builders
- **mime:** add quote, signature and forwarded block stripping
- **mime:** add charset handling and HTML to text with hidden-content detection
- **policy:** add identity engine and tool exposure matrix
- **policy:** add emergency, medical, P3 and privacy guardrails
- **domain:** add rule-based intent classifier
- **domain:** add entity extraction over the clinic catalogue
- **domain:** add Spanish date and time parsing
- **security:** add combined security assessment
- **security:** add prompt-injection detector
- **security:** add lookalike, phishing and spam scoring
- **security:** add header-based auto-reply, bounce and bulk detection
- **policy:** add auto-send gate and decision rules R01-R14
- **policy:** add output filter and grounding check
- **policy:** add data classification and redaction
- **domain:** add cedula, ticket and language utilities
- **domain:** add business calendar and SLA states
- **domain:** add enums, models and clock

### Fixes

- **docs:** fall back to PyPI for placeholder licence URLs
- **eval:** record the measured Ollama model tag in reports
- **agent:** register new patients and classify policy tickets
- **ui:** keep scrollable payload panes keyboard reachable
- **api:** serve built SPA with a valid response type
- **mail:** keep mailbox moves and business rows in sync
- **sdk:** resolve draft ticket numbers and SLA deadlines
- **pipeline:** keep unverified patient names out of P0 drafts
- **pipeline:** align corpus outcomes with canonical result labels
- **policy:** block canaries and cédulas with mixed separators

### Performance

_Sin cambios._

### Documentation

- add Spanish and English READMEs with measured results
- add hero generator and project-native SVG assets
- add Spanish architecture, policy, SDK and troubleshooting guides
- record the CI billing block and local verification
- add packaging guide and third-party notices
- add measured fake-model and Ollama evaluation results
- add the SDK guide and runnable examples
- add pipeline architecture and graph export
- add policy document and ADR 0007
- add contributing, security, code of conduct and first ADRs

### Other

- **docs:** pin the documentation deliverables
- **ui:** add screenshot capture, visual regression and demo GIF script
- add release workflow with checksums and installer verification
- add UI, docker, eval, security and bundle jobs
- add Docker image and compose bundle
- add PyInstaller spec, entry point and bundle smoke scripts
- add changelog generator and local release directory
- **ui:** add e2e and axe coverage for audit, traces, evaluation and settings
- **ui:** cover audit, traces, evaluation and settings states
- **ui:** extend Borradores and Pacientes state coverage
- **ui:** add Pacientes e2e with role gating and axe coverage
- **ui:** add Borradores e2e with diff, approval and axe coverage
- **ui:** add Bandeja and Simulador e2e with axe and fresh servers
- **ui:** cover dialog focus trap
- **ui:** ignore TypeScript build info and track pnpm policy file
- **ui:** add Playwright harness with axe checks
- **lint:** scope API test ignores and restore existing noqa markers
- **api:** cover auth, CSRF, roles, approval flows and live SSE
- **mail:** cover duplicate, oversized and suppressed ingestion paths
- **graph:** assert the auto-ack does not satisfy the SLA
- **cli:** wrap the doctor accounts query
- **config:** expose settings from the package root
- **graph:** cover lockout retry and injection containment
- **security:** allowlist the synthetic test canary in gitleaks
- **corpus:** assert raw messages carry no email defects
- **corpus:** add calibration over detectors and intent rules
- **seed:** verify appointment day, branch, duration and hours
- add lint, test matrix and security workflow
- scaffold project with uv, ruff, mypy, pytest and import-linter

# Configuración

Documento generado por `clinic-mail docs config` a partir del modelo
`clinic_email_agent.adapters.config.AgentSettings`. No editar a mano.

Todas las variables usan el prefijo `CLINIC_` (excepto `OPENAI_API_KEY`).
Los valores por defecto describen una instalación local con datos sintéticos.

<!-- BEGIN CONFIG -->
| Variable | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `CLINIC_HOME` | `Path | None` | — | Data directory root. Defaults to the platform user data directory. |
| `CLINIC_ENV` | `Literal['dev', 'demo', 'production']` | `demo` | Runtime environment; production refuses demo users. |
| `CLINIC_SYNTHETIC_DATA` | `<class 'bool'>` | `True` | Accept province-28 synthetic cédulas (demo/portfolio data). |
| `CLINIC_DEMO_CLOCK` | `<class 'bool'>` | `True` | Use the fixed demo instant 2026-12-01 09:00 instead of the system clock. |
| `CLINIC_LLM_PROVIDER` | `Literal['ollama', 'openai', 'fake']` | `ollama` | Chat model provider: ollama, openai or fake. |
| `CLINIC_LLM_MODEL` | `<class 'str'>` | `qwen2.5:7b-instruct` | Chat model tag or name. |
| `CLINIC_OLLAMA_URL` | `<class 'str'>` | `http://127.0.0.1:11434` | Base URL of the local Ollama server used by the chat and embedding adapters. |
| `CLINIC_EMBED_PROVIDER` | `Literal['ollama', 'openai', 'fake']` | `ollama` | Embedding provider: ollama, openai or fake. |
| `CLINIC_EMBED_MODEL` | `<class 'str'>` | `bge-m3` | Embedding model name or tag. |
| `CLINIC_OPENAI_MODEL` | `<class 'str'>` | `gpt-4o-mini` | OpenAI chat model (only with the [openai] extra). |
| `CLINIC_OPENAI_EMBED_MODEL` | `<class 'str'>` | `text-embedding-3-small` | OpenAI embedding model. |
| `CLINIC_OPENAI_BASE_URL` | `str | None` | — | Optional OpenAI-compatible base URL override. |
| `OPENAI_API_KEY` | `pydantic.types.SecretStr | None` | — | OpenAI API key, read from OPENAI_API_KEY only; never stored or logged. |
| `CLINIC_API_HOST` | `<class 'str'>` | `127.0.0.1` | Bind address of the HTTP API. |
| `CLINIC_API_PORT` | `<class 'int'>` | `23000` | Port of the HTTP API. |
| `CLINIC_ADMIN_PASSWORD` | `pydantic.types.SecretStr | None` | — | Initial admin password used by the first serve; never written to disk in clear. |
| `CLINIC_DEFAULT_ACCOUNT` | `<class 'str'>` | `sim` | Mail account used when a command does not name one. |
| `CLINIC_MAIL_REAL_ENABLED` | `<class 'bool'>` | `False` | Enable real IMAP/SMTP accounts; the simulator works without it. |
| `CLINIC_MAIL_ALLOW_INSECURE` | `<class 'bool'>` | `False` | Allow plaintext IMAP/SMTP or disabled certificate verification (loopback only). |
| `CLINIC_MAIL_IMAP_PASSWORD` | `pydantic.types.SecretStr | None` | — | IMAP password fallback for real accounts; prefer the OS keyring. |
| `CLINIC_MAIL_SMTP_PASSWORD` | `pydantic.types.SecretStr | None` | — | SMTP password fallback for real accounts; prefer the OS keyring. |
| `CLINIC_MAIL_OAUTH_TOKEN_COMMAND` | `str | None` | — | External command that prints an OAuth2 access token (XOAUTH2, experimental). |
| `CLINIC_POLL_INTERVAL_S` | `<class 'int'>` | `60` | Polling interval for mailboxes without IDLE support. |
| `CLINIC_POLL_BACKOFF_MAX_S` | `<class 'int'>` | `900` | Maximum exponential-backoff delay between reconnect attempts. |
| `CLINIC_IDLE_REISSUE_S` | `<class 'int'>` | `540` | IMAP IDLE re-issue interval in seconds (below the 29-minute limit). |
| `CLINIC_AUTOSEND_ENABLED` | `<class 'bool'>` | `True` | Global switch for automatic sending of P0-only replies. |
| `CLINIC_AUTOSEND_THRESHOLD` | `<class 'float'>` | `0.85` | Minimum agreement-based confidence for auto-send. |
| `CLINIC_AUTOSEND_PER_SENDER_24H` | `<class 'int'>` | `3` | Maximum automatic messages per sender in 24 hours. |
| `CLINIC_AUTOSEND_PER_HOUR` | `<class 'int'>` | `30` | Global hourly limit for automatic messages. |
| `CLINIC_ACK_ENABLED` | `<class 'bool'>` | `True` | Send RFC 3834 acknowledgements to queued or handed-off mail. |
| `CLINIC_SLA_FIRST_RESPONSE_MINUTES` | `<class 'int'>` | `120` | First-response SLA in business minutes. |
| `CLINIC_SLA_EMERGENCY_MINUTES` | `<class 'int'>` | `15` | Emergency SLA in wall-clock minutes. |
| `CLINIC_PRIVACY_SLA_DAYS` | `<class 'int'>` | `15` | Target response time for LOPDP privacy requests, in days. |
| `CLINIC_MAX_MESSAGE_BYTES` | `<class 'int'>` | `26214400` | Maximum accepted raw message size (25 MiB). |
| `CLINIC_MAX_ATTACHMENT_BYTES` | `<class 'int'>` | `5242880` | Maximum decoded attachment size (5 MiB). |
| `CLINIC_TOOL_CALL_LIMIT` | `<class 'int'>` | `6` | Maximum tool calls allowed per pipeline run. |
| `CLINIC_LOG_LEVEL` | `<class 'str'>` | `INFO` | Logging level (DEBUG, INFO, WARNING, ...). |
<!-- END CONFIG -->

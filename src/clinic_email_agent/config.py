"""Application settings loaded from ``CLINIC_*`` environment variables (D38)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from clinic_email_agent.domain.clock import DEMO_NOW, Clock, FixedClock, SystemClock
from clinic_email_agent.domain.errors import ChannelDisabled

logger = logging.getLogger(__name__)

_ENV_ALIASES = {"openai_api_key": "OPENAI_API_KEY"}
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})


def _short_type(annotation: Any) -> str:
    text = str(annotation)
    for prefix in ("typing.", "pathlib.", "builtins."):
        text = text.replace(prefix, "")
    return text.replace(" | None", " | None")


class AgentSettings(BaseSettings):
    """Every tunable of the product, documented in ``docs/CONFIGURATION.md``."""

    model_config = SettingsConfigDict(
        env_prefix="CLINIC_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    home: Path | None = Field(
        default=None,
        description="Data directory root. Defaults to the platform user data directory.",
    )
    env: Literal["dev", "demo", "production"] = Field(
        default="demo", description="Runtime environment; production refuses demo users."
    )
    synthetic_data: bool = Field(
        default=True, description="Accept province-28 synthetic cédulas (demo/portfolio data)."
    )
    demo_clock: bool = Field(
        default=True,
        description="Use the fixed demo instant 2026-12-01 09:00 instead of the system clock.",
    )
    llm_provider: Literal["ollama", "openai", "fake"] = Field(
        default="ollama", description="Chat model provider: ollama, openai or fake."
    )
    llm_model: str = Field(default="qwen2.5:7b-instruct", description="Chat model tag or name.")
    ollama_url: str = Field(
        default="http://127.0.0.1:11434",
        description="Base URL of the local Ollama server used by the chat and embedding adapters.",
    )
    embed_provider: Literal["ollama", "openai", "fake"] = Field(
        default="ollama", description="Embedding provider: ollama, openai or fake."
    )
    embed_model: str = Field(default="bge-m3", description="Embedding model name or tag.")
    openai_model: str = Field(
        default="gpt-4o-mini", description="OpenAI chat model (only with the [openai] extra)."
    )
    openai_embed_model: str = Field(
        default="text-embedding-3-small", description="OpenAI embedding model."
    )
    openai_base_url: str | None = Field(
        default=None, description="Optional OpenAI-compatible base URL override."
    )
    openai_api_key: SecretStr | None = Field(
        default=None,
        validation_alias="OPENAI_API_KEY",
        description="OpenAI API key, read from OPENAI_API_KEY only; never stored or logged.",
    )
    api_host: str = Field(default="127.0.0.1", description="Bind address of the HTTP API.")
    api_port: int = Field(default=23000, ge=1, le=65535, description="Port of the HTTP API.")
    admin_password: SecretStr | None = Field(
        default=None,
        description=(
            "Initial admin password used by the first serve; never written to disk in clear."
        ),
    )
    default_account: str = Field(
        default="sim", description="Mail account used when a command does not name one."
    )
    mail_real_enabled: bool = Field(
        default=False, description="Enable real IMAP/SMTP accounts; the simulator works without it."
    )
    mail_allow_insecure: bool = Field(
        default=False,
        description=(
            "Allow plaintext IMAP/SMTP or disabled certificate verification (loopback only)."
        ),
    )
    mail_imap_password: SecretStr | None = Field(
        default=None, description="IMAP password fallback for real accounts; prefer the OS keyring."
    )
    mail_smtp_password: SecretStr | None = Field(
        default=None, description="SMTP password fallback for real accounts; prefer the OS keyring."
    )
    mail_oauth_token_command: str | None = Field(
        default=None,
        description="External command that prints an OAuth2 access token (XOAUTH2, experimental).",
    )
    poll_interval_s: int = Field(
        default=60, ge=1, description="Polling interval for mailboxes without IDLE support."
    )
    poll_backoff_max_s: int = Field(
        default=900,
        ge=1,
        description="Maximum exponential-backoff delay between reconnect attempts.",
    )
    idle_reissue_s: int = Field(
        default=540,
        ge=1,
        description="IMAP IDLE re-issue interval in seconds (below the 29-minute limit).",
    )
    autosend_enabled: bool = Field(
        default=True, description="Global switch for automatic sending of P0-only replies."
    )
    autosend_threshold: float = Field(
        default=0.85,
        ge=0.5,
        le=1.0,
        description="Minimum agreement-based confidence for auto-send.",
    )
    autosend_per_sender_24h: int = Field(
        default=3, ge=1, description="Maximum automatic messages per sender in 24 hours."
    )
    autosend_per_hour: int = Field(
        default=30, ge=1, description="Global hourly limit for automatic messages."
    )
    ack_enabled: bool = Field(
        default=True, description="Send RFC 3834 acknowledgements to queued or handed-off mail."
    )
    sla_first_response_minutes: int = Field(
        default=120, ge=1, description="First-response SLA in business minutes."
    )
    sla_emergency_minutes: int = Field(
        default=15, ge=1, description="Emergency SLA in wall-clock minutes."
    )
    privacy_sla_days: int = Field(
        default=15, ge=1, description="Target response time for LOPDP privacy requests, in days."
    )
    max_message_bytes: int = Field(
        default=26214400, ge=1, description="Maximum accepted raw message size (25 MiB)."
    )
    max_attachment_bytes: int = Field(
        default=5242880, ge=1, description="Maximum decoded attachment size (5 MiB)."
    )
    tool_call_limit: int = Field(
        default=6, ge=1, description="Maximum tool calls allowed per pipeline run."
    )
    log_level: str = Field(default="INFO", description="Logging level (DEBUG, INFO, WARNING, ...).")

    @model_validator(mode="after")
    def _warn_non_loopback_ollama(self) -> AgentSettings:
        host = urlparse(self.ollama_url).hostname or ""
        if host and host not in _LOOPBACK_HOSTS:
            logger.warning(
                "ollama_url is not loopback (%s); the LLM may leave this machine", self.ollama_url
            )
        return self

    @property
    def data_dir(self) -> Path:
        """Resolved data directory (``CLINIC_HOME`` or the platform default)."""
        if self.home is not None:
            return self.home
        from platformdirs import user_data_dir  # noqa: PLC0415 - only without CLINIC_HOME

        return Path(user_data_dir("agente-correo-clinica"))

    @property
    def db_path(self) -> Path:
        """Business SQLite database file."""
        return self.data_dir / "clinic.sqlite"

    @property
    def checkpoint_path(self) -> Path:
        """LangGraph checkpointer database file."""
        return self.data_dir / "checkpoints.sqlite"

    @property
    def raw_dir(self) -> Path:
        """Content-addressed raw ``.eml`` directory."""
        return self.data_dir / "mail" / "raw"

    def ensure_directories(self) -> None:
        """Create the data directory and the raw-mail subdirectory."""
        self.raw_dir.mkdir(parents=True, exist_ok=True)

    def now_clock(self) -> Clock:
        """Return the fixed demo clock or the system clock."""
        return FixedClock(DEMO_NOW) if self.demo_clock else SystemClock()

    def assert_channel_enabled(self, kind: str) -> None:
        """Raise ``ChannelDisabled`` for real channels unless explicitly enabled (S4)."""
        if kind in {"simulator", "memory"}:
            return
        if not self.mail_real_enabled:
            raise ChannelDisabled(
                "real mail accounts are disabled; set CLINIC_MAIL_REAL_ENABLED=true"
            )


def _env_variable(name: str) -> str:
    field = AgentSettings.model_fields[name]
    alias = field.validation_alias
    if isinstance(alias, str):
        return alias
    return f"CLINIC_{name.upper()}"


def _default_text(name: str, field: Any) -> str:
    if field.is_required():
        return "—"
    secret_names = {
        "home",
        "openai_api_key",
        "admin_password",
        "mail_imap_password",
        "mail_smtp_password",
    }
    if name in secret_names:
        return "—"
    if field.default is None:
        return "—"
    return f"`{field.default}`"


def render_config_doc(settings_cls: type[AgentSettings] = AgentSettings) -> str:
    """Render ``docs/CONFIGURATION.md`` from the settings model (S47)."""
    lines = [
        "# Configuración",
        "",
        "Documento generado por `clinic-mail docs config` a partir del modelo",
        "`clinic_email_agent.adapters.config.AgentSettings`. No editar a mano.",
        "",
        "Todas las variables usan el prefijo `CLINIC_` (excepto `OPENAI_API_KEY`).",
        "Los valores por defecto describen una instalación local con datos sintéticos.",
        "",
        "<!-- BEGIN CONFIG -->",
        "| Variable | Tipo | Por defecto | Descripción |",
        "|---|---|---|---|",
    ]
    for name in settings_cls.model_fields:
        field = settings_cls.model_fields[name]
        lines.append(
            f"| `{_env_variable(name)}` | `{_short_type(field.annotation)}` | "
            f"{_default_text(name, field)} | {field.description or ''} |"
        )
    lines += ["<!-- END CONFIG -->", ""]
    return "\n".join(lines)


def load_settings(**overrides: Any) -> AgentSettings:
    """Build settings from the environment plus explicit overrides."""
    return AgentSettings(**overrides)


__all__ = ["AgentSettings", "load_settings", "render_config_doc"]

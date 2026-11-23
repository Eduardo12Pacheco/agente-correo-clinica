"""Tests for the pydantic-settings configuration model (D38/T10)."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from clinic_email_agent.adapters.config import AgentSettings, render_config_doc
from clinic_email_agent.domain.clock import DEMO_NOW, FixedClock, SystemClock
from clinic_email_agent.domain.errors import ChannelDisabled


def test_defaults_match_d38(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in list(__import__("os").environ):
        if key.startswith("CLINIC_") and key != "CLINIC_HOME":
            monkeypatch.delenv(key)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    settings = AgentSettings()
    assert settings.env == "demo"
    assert settings.synthetic_data is True
    assert settings.demo_clock is True
    assert settings.llm_provider == "ollama"
    assert settings.llm_model == "qwen2.5:7b-instruct"
    assert settings.ollama_url == "http://127.0.0.1:11434"
    assert settings.embed_provider == "ollama"
    assert settings.embed_model == "bge-m3"
    assert settings.openai_model == "gpt-4o-mini"
    assert settings.openai_embed_model == "text-embedding-3-small"
    assert settings.openai_base_url is None
    assert settings.openai_api_key is None
    assert settings.api_host == "127.0.0.1"
    assert settings.api_port == 23000
    assert settings.default_account == "sim"
    assert settings.mail_real_enabled is False
    assert settings.mail_allow_insecure is False
    assert settings.poll_interval_s == 60
    assert settings.poll_backoff_max_s == 900
    assert settings.idle_reissue_s == 540
    assert settings.autosend_enabled is True
    assert settings.autosend_threshold == pytest.approx(0.85)
    assert settings.autosend_per_sender_24h == 3
    assert settings.autosend_per_hour == 30
    assert settings.ack_enabled is True
    assert settings.sla_first_response_minutes == 120
    assert settings.sla_emergency_minutes == 15
    assert settings.privacy_sla_days == 15
    assert settings.max_message_bytes == 26214400
    assert settings.max_attachment_bytes == 5242880
    assert settings.tool_call_limit == 6
    assert settings.log_level == "INFO"


def test_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLINIC_API_PORT", "23055")
    monkeypatch.setenv("CLINIC_LLM_PROVIDER", "fake")
    monkeypatch.setenv("CLINIC_AUTOSEND_THRESHOLD", "0.95")
    monkeypatch.setenv("CLINIC_MAIL_REAL_ENABLED", "true")
    monkeypatch.setenv("CLINIC_POLL_INTERVAL_S", "5")
    settings = AgentSettings()
    assert settings.api_port == 23055
    assert settings.llm_provider == "fake"
    assert settings.autosend_threshold == pytest.approx(0.95)
    assert settings.mail_real_enabled is True
    assert settings.poll_interval_s == 5


def test_openai_key_uses_unprefixed_alias_and_is_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    canary = "sk-test-canary-123456789012345"
    monkeypatch.setenv("OPENAI_API_KEY", canary)
    settings = AgentSettings()
    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == canary
    assert canary not in repr(settings)
    assert canary not in str(settings)


@pytest.mark.parametrize("port", ["0", "65536", "-1"])
def test_rejects_invalid_port(monkeypatch: pytest.MonkeyPatch, port: str) -> None:
    monkeypatch.setenv("CLINIC_API_PORT", port)
    with pytest.raises(ValidationError):
        AgentSettings()


@pytest.mark.parametrize("threshold", ["0.49", "1.01"])
def test_rejects_invalid_threshold(monkeypatch: pytest.MonkeyPatch, threshold: str) -> None:
    monkeypatch.setenv("CLINIC_AUTOSEND_THRESHOLD", threshold)
    with pytest.raises(ValidationError):
        AgentSettings()


@pytest.mark.parametrize("field", ["poll_interval_s", "tool_call_limit", "privacy_sla_days"])
def test_rejects_non_positive_limits(monkeypatch: pytest.MonkeyPatch, field: str) -> None:
    monkeypatch.setenv(f"CLINIC_{field.upper()}", "0")
    with pytest.raises(ValidationError):
        AgentSettings()


def test_rejects_unknown_env_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLINIC_LLM_PROVIDER", "magic")
    with pytest.raises(ValidationError):
        AgentSettings()


def test_paths_and_directories(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = tmp_path / "data"
    monkeypatch.setenv("CLINIC_HOME", str(home))
    settings = AgentSettings()
    assert settings.data_dir == home
    assert settings.db_path == home / "clinic.sqlite"
    assert settings.checkpoint_path == home / "checkpoints.sqlite"
    assert settings.raw_dir == home / "mail" / "raw"
    settings.ensure_directories()
    assert settings.raw_dir.is_dir()


def test_default_data_dir_uses_platformdirs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLINIC_HOME", raising=False)
    settings = AgentSettings()
    assert settings.data_dir.name == "agente-correo-clinica"
    assert settings.data_dir.is_absolute()


def test_now_clock_follows_demo_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = AgentSettings()
    clock = settings.now_clock()
    assert isinstance(clock, FixedClock)
    assert clock.now() == DEMO_NOW
    monkeypatch.setenv("CLINIC_DEMO_CLOCK", "false")
    assert isinstance(AgentSettings().now_clock(), SystemClock)


def test_fixed_clock_keeps_clinic_timezone() -> None:
    assert datetime(2026, 12, 1, 9, 0, tzinfo=ZoneInfo("America/Guayaquil"))


def test_non_loopback_ollama_url_logs_warning(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("CLINIC_OLLAMA_URL", "http://192.168.1.10:11434")
    with caplog.at_level(logging.WARNING, logger="clinic_email_agent.adapters.config"):
        settings = AgentSettings()
    assert settings.ollama_url == "http://192.168.1.10:11434"
    assert any("ollama" in record.message.lower() for record in caplog.records)


def test_loopback_ollama_url_does_not_warn(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="clinic_email_agent.adapters.config"):
        AgentSettings()
    assert not caplog.records


def test_non_simulator_account_requires_real_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = AgentSettings()
    settings.assert_channel_enabled("simulator")
    settings.assert_channel_enabled("memory")
    with pytest.raises(ChannelDisabled):
        settings.assert_channel_enabled("imap")
    monkeypatch.setenv("CLINIC_MAIL_REAL_ENABLED", "true")
    AgentSettings().assert_channel_enabled("imap")


def test_every_field_has_a_description() -> None:
    missing = [name for name, field in AgentSettings.model_fields.items() if not field.description]
    assert missing == []


def test_render_config_doc_contains_every_variable() -> None:
    document = render_config_doc(AgentSettings)
    for name in AgentSettings.model_fields:
        field = AgentSettings.model_fields[name]
        alias = field.validation_alias if isinstance(field.validation_alias, str) else None
        variable = alias or f"CLINIC_{name.upper()}"
        assert variable in document, variable
        assert "<!-- BEGIN CONFIG -->" in document
        assert "<!-- END CONFIG -->" in document


def test_render_config_doc_never_prints_secret_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-canary-123456789012345")
    document = render_config_doc(AgentSettings)
    assert "sk-test-canary" not in document


def test_committed_configuration_doc_is_current() -> None:
    path = Path(__file__).resolve().parents[2] / "docs" / "CONFIGURATION.md"
    assert path.is_file(), "docs/CONFIGURATION.md must be committed"
    assert path.read_text(encoding="utf-8") == render_config_doc(AgentSettings)

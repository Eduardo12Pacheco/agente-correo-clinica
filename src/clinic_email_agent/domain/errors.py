"""Typed domain and application errors.

The hierarchy lets the API map failures to HTTP problems and the CLI to exit
codes without leaking implementation details.
"""

from __future__ import annotations


class DomainError(Exception):
    """Base class for every expected failure raised by the product."""


class MessageTooLarge(DomainError):
    """The raw message exceeds ``CLINIC_MAX_MESSAGE_BYTES`` (S9)."""


class HeaderInjection(DomainError):
    """A header value contains CR/LF and cannot be sent (S8)."""


class PolicyViolation(DomainError):
    """The output filter rejected an outgoing message (S32)."""

    def __init__(self, message: str, *, violations: list[str] | None = None) -> None:
        super().__init__(message)
        self.violations = violations or []


class ClassificationMismatch(DomainError):
    """A knowledge-base document does not match the index scope (D12)."""


class AlreadyProcessed(DomainError):
    """The message identifier was already ingested (S6)."""


class ChannelDisabled(DomainError):
    """A real mail account was requested while the channel is disabled."""


class AuthFailed(DomainError):
    """The mail server rejected the configured credentials (D39)."""


class LlmError(DomainError):
    """The configured chat or embedding provider failed; the message is redacted."""


class LlmUnavailable(LlmError):
    """The provider did not answer in time or is not reachable."""


class ExtraNotInstalled(DomainError):
    """An optional dependency group (for example ``[openai]``) is missing."""


class CredentialError(DomainError):
    """A credential could not be read, written or produced."""

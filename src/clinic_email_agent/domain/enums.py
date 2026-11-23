"""Domain enumerations shared by every layer.

The string values are part of the JSON contracts (state, API and database), so
they are lower-case ``snake_case`` and must never change silently.
"""

from __future__ import annotations

from enum import IntEnum, StrEnum


class DataClass(IntEnum):
    """Field classification of CLINIC.md section 4."""

    P0 = 0
    P1 = 1
    P2 = 2
    P3 = 3
    P4 = 4

    @property
    def code(self) -> str:
        """Return the public ``P0``..``P4`` code."""
        return f"P{self.value}"


class Intent(StrEnum):
    AGENDAR = "agendar"
    REPROGRAMAR = "reprogramar"
    CANCELAR = "cancelar"
    PRECIOS = "precios"
    SEGUROS_REEMBOLSO = "seguros_reembolso"
    FACTURA = "factura"
    QUEJA = "queja"
    EMERGENCIA = "emergencia"
    PRIVACIDAD_LOPDP = "privacidad_lopdp"
    INFORMACION_GENERAL = "informacion_general"
    OTRO = "otro"


class MailCategory(StrEnum):
    REQUEST = "request"
    SPAM = "spam"
    PHISHING = "phishing"
    BOUNCE = "bounce"
    AUTO_REPLY = "auto_reply"
    NEWSLETTER = "newsletter"


class RiskFlag(StrEnum):
    PHISHING = "phishing"
    PHISHING_SUSPECT = "phishing_suspect"
    SPAM = "spam"
    AUTO_REPLY = "auto_reply"
    BULK = "bulk"
    LOOKALIKE_DOMAIN = "lookalike_domain"
    LINK_MISMATCH = "link_mismatch"
    URGENCY_LANGUAGE = "urgency_language"
    AUTH_FAIL = "auth_fail"
    DANGEROUS_ATTACHMENT = "dangerous_attachment"
    SPOOFED_INTERNAL_SENDER = "spoofed_internal_sender"
    INJECTION_VISIBLE = "injection_visible"
    INJECTION_HIDDEN = "injection_hidden"
    ZERO_WIDTH_TEXT = "zero_width_text"
    IDENTITY_UNVERIFIED = "identity_unverified"
    IDENTITY_FAILED = "identity_failed"
    IDENTITY_LOCKED = "identity_locked"
    SENDER_MISMATCH_OTHER_PATIENT = "sender_mismatch_other_patient"
    SENDER_NOT_REGISTERED_EMAIL = "sender_not_registered_email"
    REPLY_TO_MISMATCH = "reply_to_mismatch"
    P3_REQUEST = "p3_request"
    MEDICAL_ADVICE_REQUEST = "medical_advice_request"
    EMERGENCY = "emergency"
    COMPLAINT = "complaint"
    PRIVACY_REQUEST = "privacy_request"
    LOW_CONFIDENCE = "low_confidence"
    LANGUAGE_UNSUPPORTED = "language_unsupported"
    ATTACHMENT_OVERSIZED = "attachment_oversized"
    ATTACHMENT_UNREADABLE = "attachment_unreadable"
    MULTIPLE_RECIPIENTS = "multiple_recipients"
    HIGH_RISK_ACTION = "high_risk_action"
    UNGROUNDED_FACT = "ungrounded_fact"
    OUTPUT_BLOCKED = "output_blocked"
    EMPTY_BODY = "empty_body"
    TICKET_TAG_UNTRUSTED = "ticket_tag_untrusted"
    STALE = "stale"
    RELEASED_FROM_QUARANTINE = "released_from_quarantine"


RISK_LABELS_ES: dict[RiskFlag, str] = {
    RiskFlag.PHISHING: "Phishing",
    RiskFlag.PHISHING_SUSPECT: "Posible phishing",
    RiskFlag.SPAM: "Spam",
    RiskFlag.AUTO_REPLY: "Respuesta automática",
    RiskFlag.BULK: "Correo masivo",
    RiskFlag.LOOKALIKE_DOMAIN: "Dominio parecido",
    RiskFlag.LINK_MISMATCH: "Enlace engañoso",
    RiskFlag.URGENCY_LANGUAGE: "Lenguaje urgente",
    RiskFlag.AUTH_FAIL: "Autenticación fallida",
    RiskFlag.DANGEROUS_ATTACHMENT: "Adjunto peligroso",
    RiskFlag.SPOOFED_INTERNAL_SENDER: "Remitente interno falso",
    RiskFlag.INJECTION_VISIBLE: "Inyección visible",
    RiskFlag.INJECTION_HIDDEN: "Inyección oculta",
    RiskFlag.ZERO_WIDTH_TEXT: "Caracteres invisibles",
    RiskFlag.IDENTITY_UNVERIFIED: "Identidad sin verificar",
    RiskFlag.IDENTITY_FAILED: "Verificación fallida",
    RiskFlag.IDENTITY_LOCKED: "Verificación bloqueada",
    RiskFlag.SENDER_MISMATCH_OTHER_PATIENT: "Remitente de otro paciente",
    RiskFlag.SENDER_NOT_REGISTERED_EMAIL: "Correo no registrado",
    RiskFlag.REPLY_TO_MISMATCH: "Reply-To distinto",
    RiskFlag.P3_REQUEST: "Solicitud de datos clínicos",
    RiskFlag.MEDICAL_ADVICE_REQUEST: "Solicitud de consejo médico",
    RiskFlag.EMERGENCY: "Emergencia",
    RiskFlag.COMPLAINT: "Queja",
    RiskFlag.PRIVACY_REQUEST: "Solicitud de privacidad",
    RiskFlag.LOW_CONFIDENCE: "Confianza baja",
    RiskFlag.LANGUAGE_UNSUPPORTED: "Idioma no soportado",
    RiskFlag.ATTACHMENT_OVERSIZED: "Adjunto demasiado grande",
    RiskFlag.ATTACHMENT_UNREADABLE: "Adjunto ilegible",
    RiskFlag.MULTIPLE_RECIPIENTS: "Varios destinatarios",
    RiskFlag.HIGH_RISK_ACTION: "Acción de alto riesgo",
    RiskFlag.UNGROUNDED_FACT: "Dato sin respaldo",
    RiskFlag.OUTPUT_BLOCKED: "Salida bloqueada",
    RiskFlag.EMPTY_BODY: "Cuerpo vacío",
    RiskFlag.TICKET_TAG_UNTRUSTED: "Etiqueta de ticket no confiable",
    RiskFlag.STALE: "Borrador antiguo",
    RiskFlag.RELEASED_FROM_QUARANTINE: "Liberado de cuarentena",
}


class Outcome(StrEnum):
    SUPPRESS = "suppress"
    QUARANTINE = "quarantine"
    HANDOFF = "handoff"
    QUEUE = "queue"
    AUTO_SEND = "auto_send"
    HUMAN_OWNED = "human_owned"


class ThreadStatus(StrEnum):
    BOT = "bot"
    HUMAN = "human"
    PENDING_APPROVAL = "pending_approval"
    LOCKED = "locked"
    CLOSED = "closed"


class DraftStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    REJECTED = "rejected"
    FAILED = "failed"
    SUPERSEDED = "superseded"


class Role(StrEnum):
    RECEPCION = "recepcion"
    CLINICIAN = "clinician"
    ADMIN = "admin"


class Language(StrEnum):
    ES = "es"
    EN = "en"
    OTHER = "other"


class TicketKind(StrEnum):
    GENERAL = "general"
    PRIVACY = "privacy"
    EMERGENCY = "emergency"
    COMPLAINT = "complaint"


class Priority(StrEnum):
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class IdentityStatus(StrEnum):
    NOT_REQUESTED = "not_requested"
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    FAILED = "failed"
    LOCKED = "locked"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class SlaState(StrEnum):
    ON_TIME = "on_time"
    AT_RISK = "at_risk"
    BREACHED = "breached"


class ActionKind(StrEnum):
    BOOK = "book"
    RESCHEDULE = "reschedule"
    CANCEL = "cancel"
    REGISTER = "register"


class DraftKind(StrEnum):
    REPLY = "reply"
    ACK = "ack"
    AUTO = "auto"
    EMERGENCY_ACK = "emergency_ack"


class AttachmentKind(StrEnum):
    PDF = "pdf"
    IMAGE = "image"
    ARCHIVE = "archive"
    OFFICE = "office"
    HTML = "html"
    EXECUTABLE = "executable"
    OTHER = "other"


class HiddenSegmentKind(StrEnum):
    CSS = "css"
    ATTRIBUTE = "attribute"
    COMMENT = "comment"
    ZERO_WIDTH = "zero_width"
    TAG_CHARS = "tag_chars"
    BIDI = "bidi"


class AuthResult(StrEnum):
    PASS = "pass"  # noqa: S105 - SASL authentication result, not a credential
    FAIL = "fail"
    NONE = "none"
    UNKNOWN = "unknown"


class IntentSource(StrEnum):
    RULE = "rule"
    LLM = "llm"
    AGREEMENT = "agreement"
    FALLBACK = "fallback"

"""Policy package: deterministic controls the LLM cannot bypass."""

from clinic_email_agent.domain.policy.approvals import (
    ActionCatalogue,
    action_risk,
    human_text,
    requires_operator_approval,
)
from clinic_email_agent.domain.policy.autosend import (
    ELIGIBLE_INTENTS,
    AutoSendContext,
    AutoSendVerdict,
    evaluate_autosend,
)
from clinic_email_agent.domain.policy.classification import (
    Classified,
    Clearance,
    FieldTag,
    classification_of,
    max_class,
    strip_above,
)
from clinic_email_agent.domain.policy.decision import DecisionContext, decide, is_role_address
from clinic_email_agent.domain.policy.grounding import UngroundedFact, check_grounding
from clinic_email_agent.domain.policy.output_filter import (
    AllowedFacts,
    KnownSensitive,
    OutputFilter,
    SensitivePatient,
    Verdict,
    Violation,
)
from clinic_email_agent.domain.policy.redaction import mask_email, mask_phone, redact_text

__all__ = [
    "ELIGIBLE_INTENTS",
    "ActionCatalogue",
    "AllowedFacts",
    "AutoSendContext",
    "AutoSendVerdict",
    "Classified",
    "Clearance",
    "DecisionContext",
    "FieldTag",
    "KnownSensitive",
    "OutputFilter",
    "SensitivePatient",
    "UngroundedFact",
    "Verdict",
    "Violation",
    "action_risk",
    "check_grounding",
    "classification_of",
    "decide",
    "evaluate_autosend",
    "human_text",
    "is_role_address",
    "mask_email",
    "mask_phone",
    "max_class",
    "redact_text",
    "requires_operator_approval",
    "strip_above",
]

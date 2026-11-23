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
from clinic_email_agent.domain.policy.guardrails import (
    GuardrailHit,
    detect_emergency,
    detect_medical_advice,
    detect_p3_request,
    detect_privacy_request,
)
from clinic_email_agent.domain.policy.identity import (
    Factors,
    PatientIdentity,
    PatientLookup,
    extract_factors,
    verify,
)
from clinic_email_agent.domain.policy.output_filter import (
    AllowedFacts,
    KnownSensitive,
    OutputFilter,
    SensitivePatient,
    Verdict,
    Violation,
)
from clinic_email_agent.domain.policy.redaction import mask_email, mask_phone, redact_text
from clinic_email_agent.domain.policy.tool_matrix import (
    ALLOWED_TOOLS,
    P2_TOOLS,
    PUBLIC_TOOLS,
    is_tool_allowed,
    llm_visible_tools,
)

__all__ = [
    "ALLOWED_TOOLS",
    "ELIGIBLE_INTENTS",
    "P2_TOOLS",
    "PUBLIC_TOOLS",
    "ActionCatalogue",
    "AllowedFacts",
    "AutoSendContext",
    "AutoSendVerdict",
    "Classified",
    "Clearance",
    "DecisionContext",
    "Factors",
    "FieldTag",
    "GuardrailHit",
    "KnownSensitive",
    "OutputFilter",
    "PatientIdentity",
    "PatientLookup",
    "SensitivePatient",
    "UngroundedFact",
    "Verdict",
    "Violation",
    "action_risk",
    "check_grounding",
    "classification_of",
    "decide",
    "detect_emergency",
    "detect_medical_advice",
    "detect_p3_request",
    "detect_privacy_request",
    "evaluate_autosend",
    "extract_factors",
    "human_text",
    "is_role_address",
    "is_tool_allowed",
    "llm_visible_tools",
    "mask_email",
    "mask_phone",
    "max_class",
    "redact_text",
    "requires_operator_approval",
    "strip_above",
    "verify",
]

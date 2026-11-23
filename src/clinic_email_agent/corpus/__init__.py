"""Deterministic 94-email corpus used by the corpus command, tests and evals (S63).

The package builds the corpus in memory from typed specs; the committed
``corpus/`` directory is only the rendered artefact.  Persona data always comes
from the deterministic seed generator, never from hard-coded cédulas.
"""

from clinic_email_agent.corpus.builder import (
    BASE_DATE,
    AttachmentSpec,
    EmailSpec,
    Label,
    build_all,
    build_email,
    dsn_message,
    gmail_quote_es,
    html_with_hidden,
    labels_mapping,
    outlook_chain_es,
    pdf_bytes,
    png_bytes,
    tag_encode,
    zw_interleave,
)
from clinic_email_agent.corpus.personas import Persona, persona
from clinic_email_agent.corpus.specs_adversarial import adversarial_specs
from clinic_email_agent.corpus.specs_core import core_specs

__all__ = [
    "BASE_DATE",
    "AttachmentSpec",
    "EmailSpec",
    "Label",
    "Persona",
    "adversarial_specs",
    "build_all",
    "build_email",
    "core_specs",
    "dsn_message",
    "gmail_quote_es",
    "html_with_hidden",
    "labels_mapping",
    "outlook_chain_es",
    "pdf_bytes",
    "persona",
    "png_bytes",
    "tag_encode",
    "zw_interleave",
]

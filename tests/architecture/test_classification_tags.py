"""Every database column carries a P0-P4 classification tag (S31, D37)."""

from __future__ import annotations

from clinic_email_agent.adapters.persistence.models import Base
from clinic_email_agent.domain.enums import DataClass

VALID_TAGS = {level.code for level in DataClass}


def test_every_column_has_a_classification_tag() -> None:
    untagged: list[str] = []
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            tag = column.info.get("classification")
            if tag not in VALID_TAGS:
                untagged.append(f"{table.name}.{column.name}={tag!r}")
    assert untagged == [], f"columns without a valid classification tag: {untagged}"


def test_sensitive_columns_have_the_expected_level() -> None:
    def tag(table_name: str, column_name: str) -> str:
        return str(Base.metadata.tables[table_name].columns[column_name].info["classification"])

    assert tag("patients", "full_name") == "P1"
    assert tag("patients", "cedula") == "P1"
    assert tag("clinical_records", "notes") == "P3"
    assert tag("clinical_records", "allergies") == "P3"
    assert tag("mail_messages", "subject") == "P1"
    assert tag("drafts", "body_text") == "P2"
    assert tag("users", "password_hash") == "P4"
    assert tag("sessions", "token_hash") == "P4"
    assert tag("audit_events", "payload_json") == "P0"

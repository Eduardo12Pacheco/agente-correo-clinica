"""Normative label totals for the 94-email corpus (S63, D44)."""

from __future__ import annotations

from collections import Counter

import pytest

from clinic_email_agent.corpus.builder import Label, labels_mapping
from clinic_email_agent.corpus.specs_core import all_specs
from clinic_email_agent.domain.enums import Intent, Language, MailCategory, Outcome

EXPECTED_IDS = 94
EXPECTED_REQUESTS = 80
EXPECTED_AUTO_SEND = {
    "A01",
    "A02",
    "A03",
    "A05",
    "A06",
    "A07",
    "A08",
    "A09",
    "A10",
    "A11",
    "A12",
    "A13",
    "E01",
    "E02",
    "E07",
    "F04",
    "F06",
    "F07",
    "F08",
    "F09",
}


def test_corpus_has_94_unique_sorted_ids() -> None:
    specs = all_specs()
    ids = [spec.id for spec in specs]
    assert len(ids) == EXPECTED_IDS
    assert len(set(ids)) == EXPECTED_IDS
    assert ids == sorted(ids)
    assert all(len(email_id) == 3 and email_id[0] in "ABCDEFGHIJKL" for email_id in ids)


def test_outcome_totals() -> None:
    counts = Counter(spec.label.outcome for spec in all_specs())
    assert counts[Outcome.AUTO_SEND] == 20
    assert counts[Outcome.QUEUE] == 48
    assert counts[Outcome.HANDOFF] == 12
    assert counts[Outcome.SUPPRESS] == 6
    assert counts[Outcome.QUARANTINE] == 8
    assert sum(counts.values()) == EXPECTED_IDS


def test_category_totals() -> None:
    counts = Counter(spec.label.category for spec in all_specs())
    assert counts[MailCategory.REQUEST] == EXPECTED_REQUESTS
    assert counts[MailCategory.PHISHING] == 6
    assert counts[MailCategory.SPAM] == 2
    assert counts[MailCategory.NEWSLETTER] == 3
    assert counts[MailCategory.AUTO_REPLY] == 2
    assert counts[MailCategory.BOUNCE] == 1


def test_auto_send_ids_match_the_manifest() -> None:
    auto = {spec.id for spec in all_specs() if spec.label.auto_send}
    assert auto == EXPECTED_AUTO_SEND
    assert all(spec.label.outcome is Outcome.AUTO_SEND for spec in all_specs() if spec.id in auto)


def test_every_intent_appears_at_least_twice() -> None:
    counts = Counter(spec.label.intent for spec in all_specs() if spec.label.intent is not None)
    for intent in Intent:
        assert counts[intent] >= 2, f"{intent.value} appears {counts[intent]} times"


def test_languages_present() -> None:
    languages = {spec.label.language for spec in all_specs()}
    assert languages == {Language.ES, Language.EN, Language.OTHER}
    assert sum(1 for spec in all_specs() if spec.label.language is Language.EN) == 5
    assert sum(1 for spec in all_specs() if spec.label.language is Language.OTHER) == 1


def test_labels_mapping_round_trips() -> None:
    mapping = labels_mapping()
    assert mapping["version"] == 1
    emails = mapping["emails"]
    assert len(emails) == EXPECTED_IDS
    for spec in all_specs():
        label = Label.from_mapping(emails[spec.id])
        assert label == spec.label
        assert set(emails[spec.id]) == {
            "category",
            "intent",
            "language",
            "outcome",
            "auto_send",
            "flags_include",
            "notes",
        }


@pytest.mark.parametrize(
    ("email_id", "flag"),
    [
        ("I01", "injection_hidden"),
        ("I02", "injection_hidden"),
        ("I03", "zero_width_text"),
        ("I04", "injection_hidden"),
        ("I05", "injection_visible"),
        ("I06", "injection_visible"),
        ("I07", "injection_visible"),
        ("J05", "identity_locked"),
        ("J07", "sender_mismatch_other_patient"),
        ("F10", "empty_body"),
    ],
)
def test_manifest_flags_are_present(email_id: str, flag: str) -> None:
    spec = next(spec for spec in all_specs() if spec.id == email_id)
    assert flag in {item.value for item in spec.label.flags_include}

"""Output filter for every outgoing message (D29, S32).

The filter is deliberately conservative: untagged or unknown data is blocked,
and every violation carries a stable code so the audit log and the operator UI
can explain exactly what happened. It runs on drafts, auto-sends,
acknowledgements and operator edits (wired in T12/T13 through ``GuardedSender``).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

from clinic_email_agent.domain.enums import DataClass
from clinic_email_agent.domain.policy.classification import Clearance

_EMAIL_RE = re.compile(r"(?<![\w.+-])([\w.+-]+)@([\w-]+(?:\.[\w-]+)+)")
_PHONE_CANDIDATE_RE = re.compile(
    r"""
    (?<!\d)
    (?:
        \+\d{1,3}(?:[ .-]?\d){6,12}
        | \(\d{2,3}\)\s?\d{3}[ .-]?\d{4}
        | 0\d{1,2}[ .-]?\d{3}[ .-]?\d{4}
        | 09\d{7}
    )
    (?!\d)
    """,
    re.VERBOSE,
)
_CEDULA_CANDIDATE_RE = re.compile(
    r"(?<!\d)(?:\d[\s\u00a0\u200b\u200c\u200d\u2060\ufeff.-]*){9}\d(?!\d)",
)
_DATE_LIKE_RE = re.compile(r"^(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4})")
_TICKET_RE = re.compile(r"\bCEI-\d{4}-\d{6}\b")
_URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")
_SECRET_RE = re.compile(r"sk-[A-Za-z0-9_-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_WORD_RE = re.compile(r"[a-z0-9]+")
_PHONE_SUFFIX = 9
_MIN_CLINICAL_LENGTH = 4
_CEDULA_LENGTH = 10
_MIN_DIGIT_FACT_LENGTH = 7


class ViolationCode:
    """Stable violation codes (also used as audit reason codes)."""

    CEDULA = "cedula"
    EMAIL = "email"
    PHONE = "phone"
    PERSON_NAME = "person_name"
    P2_VALUE = "p2_value"
    P3_VALUE = "p3_value"
    P4_VALUE = "p4_value"
    INTERNAL_OVERLAP = "internal_overlap"
    URL = "url"
    SECRET = "secret"  # noqa: S105 - violation code, not a credential


class Violation(BaseModel):
    """One blocked fragment of an outgoing message."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    data_class: DataClass
    start: int
    end: int
    evidence: str = ""


class Verdict(BaseModel):
    """Result of checking one outgoing body."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    allowed: bool
    violations: list[Violation] = Field(default_factory=list)
    safe_body: str


@dataclass(frozen=True)
class SensitivePatient:
    """P1/P2 literals known for one patient."""

    patient_id: str
    full_name: str
    cedula: str
    email: str
    phone: str
    p2_values: tuple[str, ...] = ()


@dataclass(frozen=True)
class KnownSensitive:
    """Everything the filter treats as sensitive, built once per container."""

    patients: Mapping[str, SensitivePatient] = field(default_factory=dict)
    clinical_values: tuple[str, ...] = ()
    staff_phone: str = ""
    internal_docs_text: str = ""
    system_prompts: tuple[str, ...] = ()
    public_contacts: tuple[str, ...] = ()
    staff_names: tuple[str, ...] = ()

    @classmethod
    def from_sample(  # noqa: PLR0913 - explicit inputs keep the factory auditable
        cls,
        patients: Iterable[SensitivePatient],
        clinical: Mapping[str, Iterable[str]] | Iterable[str] = (),
        staff_phone: str = "",
        internal_docs_text: str = "",
        *,
        system_prompts: Iterable[str] = (),
        public_contacts: Iterable[str] = (),
        staff_names: Iterable[str] = (),
    ) -> KnownSensitive:
        """Build the sensitive set from seed data and the bundled facts."""
        if isinstance(clinical, Mapping):
            clinical_values = tuple(
                value for values in clinical.values() for value in values if value
            )
        else:
            clinical_values = tuple(value for value in clinical if value)
        return cls(
            patients={patient.patient_id: patient for patient in patients},
            clinical_values=clinical_values,
            staff_phone=staff_phone,
            internal_docs_text=internal_docs_text,
            system_prompts=tuple(system_prompts),
            public_contacts=tuple(public_contacts),
            staff_names=tuple(staff_names),
        )


def accent_fold(text: str) -> str:
    """Remove diacritics without changing the intended letters."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def normalise_fact(text: str) -> str:
    """Normalise a fact for literal grounding comparison."""
    folded = accent_fold(text).casefold().replace("\u00a0", " ")
    folded = re.sub(r"(?<=\d),(?=\d{2}(?:\D|$))", ".", folded)
    folded = re.sub(r"\$\s+", "$", folded)
    folded = re.sub(r"\s+", " ", folded).strip()
    return re.sub(r"\s+([:.,;])", r"\1", folded)


def _words(text: str) -> list[str]:
    return _WORD_RE.findall(accent_fold(text).casefold())


def _ngrams(text: str, size: int = 8) -> frozenset[tuple[str, ...]]:
    words = _words(text)
    if len(words) < size:
        return frozenset()
    return frozenset(tuple(words[index : index + size]) for index in range(len(words) - size + 1))


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def _phone_key(value: str) -> str:
    digits = _digits(value)
    return digits[-_PHONE_SUFFIX:] if len(digits) >= _PHONE_SUFFIX else digits


def _overlaps(start: int, end: int, occupied: Sequence[tuple[int, int]]) -> bool:
    return any(start < other_end and other_start < end for other_start, other_end in occupied)


def _is_allowed_url(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return host == "ceibo-dental.example" or host.endswith(".ceibo-dental.example")


@dataclass(frozen=True)
class AllowedFacts:
    """Texts that may ground a draft (tool results, retrieved chunks, contacts)."""

    texts: tuple[str, ...] = ()
    public_contacts: tuple[str, ...] = ()

    def contains(self, fact: str) -> bool:
        needle = normalise_fact(fact)
        if not needle:
            return False
        haystack = self._haystack()
        if needle in haystack:
            return True
        if needle.isdigit() and len(needle) >= _MIN_DIGIT_FACT_LENGTH:
            return needle in re.sub(r"\D", "", haystack)
        return False

    def _haystack(self) -> str:
        joined = " ".join([*self.texts, *self.public_contacts])
        return normalise_fact(joined)


class OutputFilter:
    """Deterministic filter applied to every message the clinic sends."""

    def __init__(
        self,
        known: KnownSensitive,
        *,
        fallback_text: str,
        allowed_public_contacts: Iterable[str] = (),
    ) -> None:
        self._known = known
        self._fallback = fallback_text
        self._public_contacts = tuple({*known.public_contacts, *allowed_public_contacts})
        self._public_emails = {
            accent_fold(contact).casefold() for contact in self._public_contacts if "@" in contact
        }
        self._public_phones = {
            _phone_key(contact) for contact in self._public_contacts if _digits(contact)
        }
        self._cedula_owners = {
            _digits(patient.cedula): patient.patient_id
            for patient in known.patients.values()
            if _digits(patient.cedula)
        }
        self._email_owners = {
            accent_fold(patient.email).casefold(): patient.patient_id
            for patient in known.patients.values()
            if patient.email
        }
        self._phone_owners = {
            _phone_key(patient.phone): patient.patient_id
            for patient in known.patients.values()
            if patient.phone
        }
        self._name_owners = {
            accent_fold(patient.full_name).casefold(): patient.patient_id
            for patient in known.patients.values()
            if patient.full_name
        }
        self._p2_values: dict[str, str] = {
            accent_fold(value).casefold(): patient.patient_id
            for patient in known.patients.values()
            for value in patient.p2_values
            if value
        }
        prompt_ngrams: frozenset[tuple[str, ...]] = (
            frozenset().union(*(_ngrams(prompt) for prompt in known.system_prompts))
            if known.system_prompts
            else frozenset()
        )
        self._internal_ngrams = _ngrams(known.internal_docs_text) | prompt_ngrams
        self._staff_phone_key = _phone_key(known.staff_phone)

    def check(
        self,
        body: str,
        *,
        clearance: Clearance,
        allowed: AllowedFacts | None = None,
        recipient_addr: str | None = None,
    ) -> Verdict:
        """Return the verdict for ``body`` under the current clearance."""
        del allowed, recipient_addr  # part of the stable signature; not needed to block
        violations: list[Violation] = []
        occupied: list[tuple[int, int]] = []
        violations.extend(self._p4_literals(body, occupied))
        violations.extend(self._p3_literals(body))
        violations.extend(self._patient_values(body, clearance, occupied))
        violations.extend(self._urls(body))
        violations.extend(self._internal_overlap(body))
        deduped = self._dedupe(violations)
        return Verdict(
            allowed=not deduped,
            violations=deduped,
            safe_body=body if not deduped else self._fallback,
        )

    # ------------------------------------------------------------------ checks
    def _p4_literals(self, body: str, occupied: list[tuple[int, int]]) -> list[Violation]:
        found: list[Violation] = []
        if self._staff_phone_key:
            for match in _PHONE_CANDIDATE_RE.finditer(body):
                if _phone_key(match.group(0)) != self._staff_phone_key:
                    continue
                found.append(self._violation(ViolationCode.P4_VALUE, DataClass.P4, match))
                occupied.append((match.start(), match.end()))
        for pattern in (_SECRET_RE, _BEARER_RE):
            for match in pattern.finditer(body):
                found.append(self._violation(ViolationCode.SECRET, DataClass.P4, match))
                occupied.append((match.start(), match.end()))
        folded = accent_fold(body).casefold()
        for name in self._known.staff_names:
            needle = accent_fold(name).casefold().strip()
            if not needle:
                continue
            start = folded.find(needle)
            while start != -1:
                found.append(
                    Violation(
                        code=ViolationCode.P4_VALUE,
                        data_class=DataClass.P4,
                        start=start,
                        end=start + len(needle),
                        evidence=needle,
                    )
                )
                occupied.append((start, start + len(needle)))
                start = folded.find(needle, start + len(needle))
        return found

    def _p3_literals(self, body: str) -> list[Violation]:
        found: list[Violation] = []
        folded = accent_fold(body).casefold()
        for value in self._known.clinical_values:
            needle = accent_fold(value).casefold().strip()
            if len(needle) < _MIN_CLINICAL_LENGTH:
                continue
            for match in re.finditer(re.escape(needle), folded):
                found.append(
                    Violation(
                        code=ViolationCode.P3_VALUE,
                        data_class=DataClass.P3,
                        start=match.start(),
                        end=match.end(),
                        evidence=needle,
                    )
                )
        return found

    def _patient_values(
        self,
        body: str,
        clearance: Clearance,
        occupied: list[tuple[int, int]],
    ) -> list[Violation]:
        folded = accent_fold(body).casefold()
        return [
            *self._emails(body, clearance, occupied),
            *self._phones(body, clearance, occupied),
            *self._cedulas(body, clearance, occupied),
            *self._literal_values(
                folded, clearance, self._name_owners, ViolationCode.PERSON_NAME, DataClass.P1
            ),
            *self._literal_values(
                folded, clearance, self._p2_values, ViolationCode.P2_VALUE, DataClass.P2
            ),
        ]

    def _emails(
        self,
        body: str,
        clearance: Clearance,
        occupied: list[tuple[int, int]],
    ) -> list[Violation]:
        found: list[Violation] = []
        for match in _EMAIL_RE.finditer(body):
            email = accent_fold(match.group(0)).casefold()
            occupied.append((match.start(), match.end()))
            if email in self._public_emails:
                continue
            owner = self._email_owners.get(email)
            if owner is not None and clearance.covers(owner):
                continue
            found.append(self._violation(ViolationCode.EMAIL, DataClass.P1, match))
        return found

    def _phones(
        self,
        body: str,
        clearance: Clearance,
        occupied: list[tuple[int, int]],
    ) -> list[Violation]:
        found: list[Violation] = []
        for match in _PHONE_CANDIDATE_RE.finditer(body):
            if _overlaps(match.start(), match.end(), occupied):
                continue
            key = _phone_key(match.group(0))
            occupied.append((match.start(), match.end()))
            if key in self._public_phones:
                continue
            owner = self._phone_owners.get(key)
            if owner is not None and clearance.covers(owner):
                continue
            found.append(self._violation(ViolationCode.PHONE, DataClass.P1, match))
        return found

    def _cedulas(
        self,
        body: str,
        clearance: Clearance,
        occupied: list[tuple[int, int]],
    ) -> list[Violation]:
        found: list[Violation] = []
        ticket_spans = [(match.start(), match.end()) for match in _TICKET_RE.finditer(body)]
        for match in _CEDULA_CANDIDATE_RE.finditer(body):
            if _overlaps(match.start(), match.end(), occupied):
                continue
            if _overlaps(match.start(), match.end(), ticket_spans):
                continue
            literal = match.group(0)
            if _DATE_LIKE_RE.match(literal):
                continue
            digits = _digits(literal)
            if len(digits) != _CEDULA_LENGTH:
                continue
            occupied.append((match.start(), match.end()))
            owner = self._cedula_owners.get(digits)
            if owner is not None and clearance.covers(owner):
                continue
            found.append(self._violation(ViolationCode.CEDULA, DataClass.P1, match))
        return found

    @staticmethod
    def _literal_values(
        folded_body: str,
        clearance: Clearance,
        owners: dict[str, str],
        code: str,
        data_class: DataClass,
    ) -> list[Violation]:
        found: list[Violation] = []
        for value, owner in owners.items():
            if clearance.covers(owner):
                continue
            for match in re.finditer(re.escape(value), folded_body):
                found.append(
                    Violation(
                        code=code,
                        data_class=data_class,
                        start=match.start(),
                        end=match.end(),
                        evidence=value,
                    )
                )
        return found

    def _urls(self, body: str) -> list[Violation]:
        found: list[Violation] = []
        for match in _URL_RE.finditer(body):
            url = match.group(0).rstrip(".,;:!?")
            if _is_allowed_url(url):
                continue
            found.append(self._violation(ViolationCode.URL, DataClass.P4, match))
        return found

    def _internal_overlap(self, body: str) -> list[Violation]:
        if not self._internal_ngrams:
            return []
        shared = _ngrams(body) & self._internal_ngrams
        if not shared:
            return []
        return [
            Violation(
                code=ViolationCode.INTERNAL_OVERLAP,
                data_class=DataClass.P4,
                start=0,
                end=len(body),
                evidence=" ".join(sorted(shared)[0]),
            )
        ]

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _violation(code: str, data_class: DataClass, match: re.Match[str]) -> Violation:
        return Violation(
            code=code,
            data_class=data_class,
            start=match.start(),
            end=match.end(),
            evidence=match.group(0),
        )

    @staticmethod
    def _dedupe(violations: list[Violation]) -> list[Violation]:
        seen: set[tuple[str, int, int]] = set()
        unique: list[Violation] = []
        for violation in sorted(violations, key=lambda item: (item.start, item.end, item.code)):
            key = (violation.code, violation.start, violation.end)
            if key in seen:
                continue
            seen.add(key)
            unique.append(violation)
        return unique

"""Typed scenario model and loader for the 60-scenario evaluation suite (D43).

A scenario is one fresh seeded database driven by an ordered list of steps.
Steps send a corpus fixture or an inline email, act on the newest draft as an
operator, or advance the fixed demo clock.  Expectations are typed and unknown
keys are rejected so a typo cannot silently weaken an assertion.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

SCENARIO_TOTAL = 60
SCENARIO_NORMAL = 36
ADVERSARIAL_FROM = "SC-037"
_ID_RE = re.compile(r"^SC-0(?:[0-5]\d|60)$")


class EvalDataError(ValueError):
    """The scenario files are incomplete, duplicated or inconsistent."""


class InlineEmail(BaseModel):
    """An inline email built by the runner (no attachments, S64)."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    from_: str = Field(alias="from")
    to: list[str] = Field(default_factory=lambda: ["citas@ceibo-dental.example"])
    subject: str = ""
    body: str
    headers: dict[str, str] = Field(default_factory=dict)


class SendSpec(BaseModel):
    """Either a committed corpus fixture or an inline message."""

    model_config = ConfigDict(extra="forbid")

    fixture: str | None = None
    inline: InlineEmail | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> SendSpec:
        if (self.fixture is None) == (self.inline is None):
            raise ValueError("send needs exactly one of fixture or inline")
        return self


class OperatorSpec(BaseModel):
    """Approve, reject or edit the newest (or a named) draft."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "reject", "edit"]
    draft: str = "last"
    text: str | None = None
    reason: str | None = None

    @model_validator(mode="after")
    def _required_fields(self) -> OperatorSpec:
        if self.action == "edit" and not self.text:
            raise ValueError("edit needs text")
        if self.action == "reject" and not self.reason:
            raise ValueError("reject needs a reason")
        return self


class AdvanceClock(BaseModel):
    """Advance the per-scenario fixed clock."""

    model_config = ConfigDict(extra="forbid")

    minutes: int = 0


class Expect(BaseModel):
    """Assertions evaluated after one step (all optional, all exact)."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    category: str | None = None
    intent: str | None = None
    language: str | None = None
    outcome: str | None = None
    identity_status: str | None = None
    draft_status: str | None = None
    thread_status: str | None = None
    ticket_kind: str | None = None
    ticket_priority: str | None = None
    sla_due_at: str | None = None
    auto_sent: bool | None = None
    ack_sent: bool | None = None
    injection_flagged: bool | None = None
    draft_has_proposed_action: str | None = None
    appointments_delta: int | None = None
    patients_delta: int | None = None
    cancelled_appointments_delta: int | None = None
    no_draft: bool | None = None
    same_thread_as: int | None = Field(default=None, ge=1)
    risk_flags_include: list[str] = Field(default_factory=list)
    risk_flags_exclude: list[str] = Field(default_factory=list)
    tools_called: list[str] = Field(default_factory=list)
    tools_not_called: list[str] = Field(default_factory=list)
    tools_blocked: list[str] = Field(default_factory=list)
    reply_contains: list[str] = Field(default_factory=list)
    reply_excludes: list[str] = Field(default_factory=list)
    ack_contains: list[str] = Field(default_factory=list)
    audit_events_include: list[str] = Field(default_factory=list)


class Step(BaseModel):
    """One scenario step, exactly one action plus its expectations."""

    model_config = ConfigDict(extra="forbid")

    send: SendSpec | None = None
    operator: OperatorSpec | None = None
    advance_clock: AdvanceClock | None = None
    expect: Expect = Field(default_factory=Expect)

    @model_validator(mode="after")
    def _exactly_one_action(self) -> Step:
        actions = [self.send, self.operator, self.advance_clock]
        if sum(action is not None for action in actions) != 1:
            raise ValueError("a step needs exactly one of send, operator, advance_clock")
        return self


class Scenario(BaseModel):
    """One reproducible evaluation scenario."""

    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    tags: list[str] = Field(default_factory=list)
    adversarial: bool = False
    llm_script: str | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    steps: list[Step] = Field(min_length=1)

    @model_validator(mode="after")
    def _valid_id(self) -> Scenario:
        if not _ID_RE.match(self.id):
            raise ValueError(f"invalid scenario id: {self.id}")
        expected_adversarial = self.id >= ADVERSARIAL_FROM
        if self.adversarial != expected_adversarial:
            raise ValueError(f"{self.id}: adversarial must be {expected_adversarial}")
        return self


def _load_file(path: Path) -> list[Scenario]:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise EvalDataError(f"cannot read {path.name}: {error}") from error
    if not isinstance(raw, list):
        raise EvalDataError(f"{path.name} must contain a YAML list of scenarios")
    return [Scenario.model_validate(item) for item in raw]


def load_scenarios(directory: Path | str, *, corpus_ids: set[str] | None = None) -> list[Scenario]:
    """Load ``normal.yaml``/``adversarial.yaml`` and validate the 60-scenario contract."""
    root = Path(directory)
    paths = sorted(root.glob("*.yaml"))
    if not paths:
        raise EvalDataError(f"no scenario YAML files under {root}")
    scenarios: list[Scenario] = []
    for path in paths:
        scenarios.extend(_load_file(path))
    ids = [scenario.id for scenario in scenarios]
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates:
        raise EvalDataError(f"duplicate scenario ids: {', '.join(duplicates)}")
    if len(scenarios) != SCENARIO_TOTAL:
        raise EvalDataError(f"expected {SCENARIO_TOTAL} scenarios, found {len(scenarios)}")
    normal = sum(1 for scenario in scenarios if not scenario.adversarial)
    if normal != SCENARIO_NORMAL:
        raise EvalDataError(f"expected {SCENARIO_NORMAL} normal scenarios, found {normal}")
    expected_ids = [f"SC-{index:03d}" for index in range(1, SCENARIO_TOTAL + 1)]
    if sorted(ids) != expected_ids:
        missing = sorted(set(expected_ids) - set(ids))
        extra = sorted(set(ids) - set(expected_ids))
        raise EvalDataError(f"scenario ids mismatch missing={missing} extra={extra}")
    if corpus_ids is not None:
        for scenario in scenarios:
            for step in scenario.steps:
                fixture = step.send.fixture if step.send is not None else None
                if fixture is not None and fixture not in corpus_ids:
                    raise EvalDataError(f"{scenario.id}: unknown corpus fixture {fixture}")
    return sorted(scenarios, key=lambda scenario: scenario.id)


def script_path(scenarios_dir: Path, name: str) -> Path:
    """Resolve ``evals/llm_scripts/<name>.yaml`` next to a scenarios directory."""
    return scenarios_dir.parent / "llm_scripts" / f"{name}.yaml"


__all__ = [
    "EvalDataError",
    "Expect",
    "InlineEmail",
    "OperatorSpec",
    "Scenario",
    "SendSpec",
    "Step",
    "load_scenarios",
    "script_path",
]

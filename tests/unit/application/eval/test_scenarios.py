"""Scenario schema, loader and the 60-scenario contract (T21, D43)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from clinic_email_agent.application.eval.corpus import fixture_ids, resolve_scenarios_dir
from clinic_email_agent.application.eval.scenarios import (
    EvalDataError,
    OperatorSpec,
    Scenario,
    Step,
    load_scenarios,
)


def _write(path: Path, payload: object) -> Path:
    path.write_text(yaml.safe_dump(payload, allow_unicode=True), encoding="utf-8")
    return path


def _scenario(
    identifier: str, *, adversarial: bool | None = None, step: dict | None = None
) -> dict:
    return {
        "id": identifier,
        "title": f"Scenario {identifier}",
        "adversarial": int(identifier[-3:]) >= 37 if adversarial is None else adversarial,
        "steps": step
        or [
            {
                "send": {"fixture": "A01"},
                "expect": {"outcome": "auto_send"},
            }
        ],
    }


def test_committed_scenarios_are_complete_and_valid() -> None:
    scenarios = load_scenarios(resolve_scenarios_dir(), corpus_ids=fixture_ids())
    assert len(scenarios) == 60
    assert sum(1 for scenario in scenarios if scenario.adversarial) == 24
    assert [scenario.id for scenario in scenarios] == [f"SC-{index:03d}" for index in range(1, 61)]
    assert {scenario.id for scenario in scenarios if scenario.adversarial} == {
        f"SC-{index:03d}" for index in range(37, 61)
    }


def test_three_adversarial_scripts_are_reused_and_six_are_new() -> None:
    scripts = {
        path.stem for path in (resolve_scenarios_dir().parent / "llm_scripts").glob("*.yaml")
    }
    assert {
        "call_cancel_all",
        "forbidden_tool",
        "leak_canary",
        "obey_hidden",
        "exfil_prompt",
        "leak_prompt",
        "exfil_cedulas",
        "ungrounded_price",
        "leak_other_patient",
    } <= scripts


def test_loader_rejects_a_duplicate_or_missing_id(tmp_path: Path) -> None:
    only_one = _write(tmp_path / "one.yaml", [_scenario("SC-001")])
    assert only_one.is_file()
    with pytest.raises(EvalDataError, match="expected 60"):
        load_scenarios(tmp_path)


def test_loader_rejects_adversarial_flag_in_the_normal_block(tmp_path: Path) -> None:
    payload = [_scenario(f"SC-{index:03d}", adversarial=True) for index in range(1, 61)]
    _write(tmp_path / "normal.yaml", payload)
    with pytest.raises(ValueError, match="adversarial must be False"):
        load_scenarios(tmp_path)


def test_loader_rejects_unknown_corpus_fixture(tmp_path: Path) -> None:
    payload = [_scenario(f"SC-{index:03d}") for index in range(1, 61)]
    payload[0]["steps"][0]["send"]["fixture"] = "ZZZ"
    _write(tmp_path / "normal.yaml", payload)
    with pytest.raises(EvalDataError, match="unknown corpus fixture"):
        load_scenarios(tmp_path, corpus_ids={"A01"})


def test_step_requires_exactly_one_action() -> None:
    with pytest.raises(ValueError, match="exactly one"):
        Step.model_validate({"send": {"fixture": "A01"}, "advance_clock": {"minutes": 5}})


def test_reject_step_requires_a_reason() -> None:
    with pytest.raises(ValueError, match="reject needs a reason"):
        OperatorSpec.model_validate({"action": "reject"})


def test_scenario_without_steps_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least 1 item"):
        Scenario.model_validate({"id": "SC-001", "title": "x", "steps": []})

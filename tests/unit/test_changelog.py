"""Release changelog generation from Conventional Commits (T22, S72)."""

from __future__ import annotations

from pathlib import Path

from scripts.changelog import build_changelog, commits_between, render_changelog


def test_render_groups_conventional_commits_in_release_order() -> None:
    subjects = [
        "feat(ui): add draft editor",
        "fix(policy): block leaked phone numbers",
        "perf(rag): cache embeddings",
        "docs: document packaging",
        "chore(deps): bump ruff",
        "ci: add bundle matrix",
        "feat(api): add eval runs",
        "revert: undo noisy layout",
    ]

    rendered = render_changelog(subjects, title="Changes")

    assert rendered.startswith("# Changes\n")
    features = rendered.index("## Features")
    fixes = rendered.index("## Fixes")
    performance = rendered.index("## Performance")
    documentation = rendered.index("## Documentation")
    other = rendered.index("## Other")
    assert features < fixes < performance < documentation < other
    assert "add draft editor" in rendered
    assert "add eval runs" in rendered
    assert "block leaked phone numbers" in rendered
    assert "cache embeddings" in rendered
    assert "document packaging" in rendered
    assert "add bundle matrix" in rendered
    assert "undo noisy layout" in rendered


def test_breaking_change_marker_moves_entry_to_its_own_section() -> None:
    rendered = render_changelog(
        ["feat(api)!: rename the events endpoint", "feat: keep the old one"],
        title="v0.2.0",
    )

    assert "### Breaking changes" in rendered
    breaking = rendered.split("### Breaking changes", 1)[1]
    assert "rename the events endpoint" in breaking
    assert breaking.index("rename the events endpoint") >= 0
    assert "keep the old one" not in breaking


def test_unknown_and_non_conventional_subjects_land_in_other() -> None:
    rendered = render_changelog(["wip: something", "plain commit subject"], title="Changes")

    other = rendered.split("## Other", 1)[1]
    assert "- something" in other
    assert "- plain commit subject" in other


def test_scope_is_kept_visible_in_the_bullet() -> None:
    rendered = render_changelog(["feat(policy): add R15"], title="Changes")

    assert "- **policy:** add R15" in rendered


def test_no_commits_renders_an_honest_empty_line() -> None:
    rendered = render_changelog([], title="Changes")

    assert "## Features" in rendered
    assert "_No changes in this range._" in rendered


def test_build_changelog_reads_git_subjects_from_a_range(tmp_path: Path) -> None:
    subjects = build_changelog("HEAD", "HEAD", repo=tmp_path)
    assert subjects == []

    # A real repository range yields the same subjects git reports.
    repo = Path(__file__).resolve().parents[2]
    subjects = commits_between("HEAD", "HEAD", repo=repo)
    assert subjects == []

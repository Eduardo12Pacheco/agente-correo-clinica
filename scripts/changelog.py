"""Generate release notes from Conventional Commits (T22, S72).

Usage::

    python scripts/changelog.py <previous-tag> <tag> [--repo PATH] [--out FILE]

The parser is intentionally small and deterministic: it groups commit subjects by
Conventional Commit type and renders Markdown sections in release order. It is
covered by ``tests/unit/test_changelog.py``.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

SECTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Features", ("feat",)),
    ("Fixes", ("fix",)),
    ("Performance", ("perf",)),
    ("Documentation", ("docs",)),
    ("Other", ("build", "ci", "chore", "refactor", "test", "style", "revert")),
)

_COMMIT_RE = re.compile(
    r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]*)\))?(?P<breaking>!)?:\s+(?P<subject>.+)$",
    re.IGNORECASE,
)
_EMPTY = "_No changes in this range._"


def parse_subject(subject: str) -> tuple[str, str | None, bool, str]:
    """Return ``(type, scope, breaking, text)`` for a commit subject."""
    match = _COMMIT_RE.match(subject.strip())
    if match is None:
        return "other", None, False, subject.strip()
    return (
        match.group("type").lower(),
        match.group("scope"),
        bool(match.group("breaking")),
        match.group("subject").strip(),
    )


def _bullet(text: str, scope: str | None) -> str:
    if scope:
        return f"- **{scope}:** {text}"
    return f"- {text}"


def render_changelog(subjects: Iterable[str], *, title: str = "Changelog") -> str:
    """Render grouped Markdown sections from Conventional Commit subjects."""
    grouped: dict[str, list[str]] = {name: [] for name, _ in SECTIONS}
    breaking: list[str] = []
    total = 0
    for subject in subjects:
        commit_type, scope, is_breaking, text = parse_subject(subject)
        if not text:
            continue
        total += 1
        bullet = _bullet(text, scope)
        if is_breaking:
            breaking.append(bullet)
        section = next(
            (name for name, types in SECTIONS if commit_type in types),
            "Other",
        )
        grouped[section].append(bullet)

    lines = [f"# {title}", ""]
    if total == 0:
        lines.extend([_EMPTY, ""])
    for name, _ in SECTIONS:
        lines.append(f"## {name}")
        lines.append("")
        entries = grouped[name]
        lines.extend(entries if entries else ["_Sin cambios._"])
        lines.append("")
    if breaking:
        lines.append("### Breaking changes")
        lines.append("")
        lines.extend(breaking)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def commits_between(previous: str, tag: str, *, repo: Path) -> list[str]:
    """Return the commit subjects in ``previous..tag`` (best effort)."""
    command = ["git", "log", f"{previous}..{tag}", "--pretty=%s"]
    result = subprocess.run(  # noqa: S603 - fixed argv, no shell
        command,
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return []
    return [line for line in result.stdout.splitlines() if line.strip()]


def build_changelog(previous: str, tag: str, *, repo: Path) -> list[str]:
    """Alias kept explicit for callers that only want the subject list."""
    return commits_between(previous, tag, repo=repo)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render release notes from Conventional Commits.")
    parser.add_argument("previous", help="Previous tag (exclusive).")
    parser.add_argument("tag", help="Tag being released (inclusive).")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Repository root.")
    parser.add_argument("--out", type=Path, default=None, help="Write Markdown to this file.")
    args = parser.parse_args(argv)

    rendered = render_changelog(
        commits_between(args.previous, args.tag, repo=args.repo),
        title=f"Release {args.tag}",
    )
    if args.out is not None:
        args.out.write_text(rendered, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    raise SystemExit(main())

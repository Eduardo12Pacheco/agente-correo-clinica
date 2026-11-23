"""The 94-email corpus must produce the labelled outcomes (T9/T14 calibration).

The corpus labels are the contract: this test fails when a detector, template
or gate drifts away from the manifest, and it is the observable acceptance of
``clinic-mail process --from-dir corpus/eml``.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import yaml

CORPUS = Path("corpus")
EXPECTED_COUNTS = {
    "auto_send": 20,
    "queue": 48,
    "handoff": 12,
    "suppress": 6,
    "quarantine": 8,
}


def test_corpus_outcomes_match_labels(make_pipeline) -> None:
    pipeline = make_pipeline()
    labels = yaml.safe_load((CORPUS / "labels.yaml").read_text(encoding="utf-8"))["emails"]
    counts: Counter[str] = Counter()
    mismatches: list[str] = []
    for path in sorted((CORPUS / "eml").glob("*.eml")):
        result = pipeline.run(path.read_bytes())
        counts[result.outcome] += 1
        expected = labels[path.stem]["outcome"]
        if result.outcome != expected:
            mismatches.append(f"{path.stem}: expected {expected}, got {result.outcome}")
    assert not mismatches, "\n".join(mismatches)
    assert dict(counts) == EXPECTED_COUNTS

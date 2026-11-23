"""Reciprocal Rank Fusion: exact scores and normalisation (D12, T11)."""

from __future__ import annotations

import pytest

from clinic_email_agent.adapters.rag.rrf import fuse, normalise


@pytest.mark.unit
def test_fuse_sums_reciprocal_ranks_with_k_60() -> None:
    scores = fuse([[1, 2, 3], [3, 1, 2]])

    assert scores[1] == pytest.approx(1 / 61 + 1 / 62)
    assert scores[2] == pytest.approx(1 / 62 + 1 / 63)
    assert scores[3] == pytest.approx(1 / 63 + 1 / 61)
    assert scores[1] > scores[2]


@pytest.mark.unit
def test_fuse_does_not_double_count_a_duplicate_inside_one_list() -> None:
    scores = fuse([[1, 1, 2]])
    assert scores[1] == pytest.approx(1 / 61)
    assert scores[2] == pytest.approx(1 / 62)


@pytest.mark.unit
def test_norm_rrf_is_one_for_rank_one_in_both_lists() -> None:
    scores = fuse([[1, 2], [1, 2]])
    normalised = normalise(scores, n_lists=2)
    assert normalised[1] == pytest.approx(1.0)
    assert normalised[2] < 1.0


@pytest.mark.unit
def test_norm_rrf_is_half_for_rank_one_in_one_of_two_lists() -> None:
    scores = fuse([[1], [2]])
    normalised = normalise(scores, n_lists=2)
    assert normalised[1] == pytest.approx(0.5)
    assert normalised[2] == pytest.approx(0.5)


@pytest.mark.unit
def test_norm_rrf_is_one_with_a_single_list() -> None:
    normalised = normalise(fuse([[4, 5]]), n_lists=1)
    assert normalised[4] == pytest.approx(1.0)


@pytest.mark.unit
def test_empty_lists_produce_no_scores() -> None:
    assert fuse([]) == {}
    assert fuse([[], []]) == {}
    assert normalise({}, n_lists=2) == {}

"""Check v0.4 model summaries with synthetic start-end conditions."""

import pytest

from village.evaluation.protocol import AXES, STUDENTS, TEACHER
from village.evaluation.judge_v04_summary import summarize

BASE, V1 = "Qwen3.5-4B-base", "Qwen3.5-4B-v1"


def row(model=BASE, seed=1, **changes):
    return (
        dict(
            model=model,
            event="coin",
            seed=seed,
            npc="ada",
            question_id="story",
            retry_free=True,
            **dict.fromkeys(AXES, 3),
        )
        | changes
    )


def test_each_axis_uses_its_own_observed_scores_and_matched_pairs():
    rows = [
        row(V1, 1, faithfulness=5, retry_free=False),
        row(V1, 2, faithfulness=1),
        row(V1, 3, faithfulness=4),
        row(V1, 4, faithfulness=2),
        row(BASE, 4, faithfulness=None),
        row(BASE, 3, faithfulness=4),
        row(BASE, 2, faithfulness=2),
        row(BASE, 1, faithfulness=1),
        row(BASE, 5, faithfulness=5),
    ]
    report = summarize(rows)
    assert report == summarize(rows[::-1])
    assert report["by_model"][V1]["faithfulness"] == dict(
        n=4, total=4, missing=0, mean=3
    )
    assert report["by_model"][BASE]["faithfulness"] == dict(
        n=4, total=5, missing=1, mean=3
    )
    comparison = report["v1_minus_base"][V1]
    assert comparison["matched_conditions"] == 4
    assert comparison["axes"]["faithfulness"] == dict(
        n=3,
        missing=1,
        mean_left=10 / 3,
        mean_right=7 / 3,
        mean_delta=1,
        wins=1,
        ties=1,
        losses=1,
    )
    assert comparison["axes"]["temporal_coherence"]["ties"] == 4
    assert report["student_minus_teacher"] == {}


def test_only_same_size_students_and_student_to_teacher_comparisons():
    rows = [row(model) for model in STUDENTS] + [row(TEACHER, plausibility=5)]
    report = summarize(rows)
    assert set(report["by_model"]) == {*STUDENTS, TEACHER}
    assert set(report["v1_minus_base"]) == set(STUDENTS[1::2])
    for base, v1 in zip(STUDENTS[::2], STUDENTS[1::2], strict=True):
        pair = report["v1_minus_base"][v1]
        assert (pair["left"], pair["right"]) == (v1, base)
        assert set(pair["axes"]) == set(AXES)
    assert set(report["student_minus_teacher"]) == set(STUDENTS)
    for model, pair in report["student_minus_teacher"].items():
        assert (pair["left"], pair["right"]) == (model, TEACHER)
        assert pair["axes"]["plausibility"]["mean_delta"] == -2
        assert pair["axes"]["plausibility"]["losses"] == 1


def test_unmatched_conditions_and_absent_scores_never_supply_defaults():
    assert summarize([]) == dict(
        by_model={}, v1_minus_base={}, student_minus_teacher={}
    )
    report = summarize(
        [
            row(BASE, event="bread"),
            row(BASE, seed=2),
            row(BASE, npc="ben"),
            row(BASE, question_id="news"),
            row(V1, temporal_coherence=None),
            row(TEACHER),
        ]
    )
    assert report["v1_minus_base"][V1]["matched_conditions"] == 0
    assert report["v1_minus_base"][V1]["axes"]["faithfulness"]["n"] == 0
    assert report["by_model"][V1]["temporal_coherence"] == dict(
        total=1, missing=1, n=0, mean=None
    )
    pair = report["student_minus_teacher"][V1]
    assert pair["matched_conditions"] == 1
    assert pair["axes"]["temporal_coherence"] == dict(
        n=0,
        missing=1,
        mean_left=None,
        mean_right=None,
        mean_delta=None,
        wins=0,
        ties=0,
        losses=0,
    )


def test_retry_status_does_not_distinguish_duplicate_conditions():
    with pytest.raises(ValueError, match="duplicate"):
        summarize([row(), row(retry_free=False, faithfulness=1)])


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        {},
        [None],
        [row(extra=True)],
        [row(model="unknown")],
        [row(event=" ")],
        [row(npc=2)],
        [row(question_id=None)],
        [row(seed=True)],
        [row(seed="1")],
        [row(retry_free=1)],
        [row(faithfulness=True)],
        [row(character_consistency=4.0)],
        [row(plausibility=0)],
        [row(temporal_coherence=6)],
        [{k: v for k, v in row().items() if k != "faithfulness"}],
    ],
)
def test_reject_invalid_input(invalid):
    with pytest.raises(ValueError):
        summarize(invalid)

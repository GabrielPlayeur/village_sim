"""Only the three observed v0.4 structural defects are recoverable."""

import json

import pytest

from village.evaluation import judge_v04
from village.evaluation.judge_v04_repair import recover


def interview(answer):
    return {"messages": [], "response": {"answer": answer, "emotion": "neutral"}}


ITEM = {"start": interview("Before."), "end": interview("After.")}
REVIEW = {"review_flag": True, "review_reason": "Check the source."}
NO_REVIEW = {"review_flag": False, "review_reason": None}
AXES = ("faithfulness", "character_consistency", "plausibility")


def single():
    reason = 'A literal }}, "review_flag": in a reason must survive.'
    return {
        axis: dict(score=i, quote="After.", reason=reason)
        for i, axis in enumerate(AXES, 1)
    }


def pair():
    return dict(
        score=4,
        start_quote="Before.",
        end_quote="After.",
        reason="The position changed.",
    )


def check_recovery(task, raw, rule, expected):
    with pytest.raises(ValueError):
        judge_v04.validate_decision(task, ITEM, raw)
    result = recover(task, ITEM, raw)
    assert result == {"rule": rule, "decision": expected}
    fixed = json.dumps(result["decision"])
    assert judge_v04.validate_decision(task, ITEM, fixed) == expected
    assert recover(task, ITEM, fixed) is None


@pytest.mark.parametrize("review", [REVIEW, NO_REVIEW])
def test_single_remove_only_the_premature_root_close(review):
    raw = " \n" + json.dumps(single()) + " \t,\n" + json.dumps(review)[1:]
    check_recovery("single", raw, "single_extra_brace", single() | review)


@pytest.mark.parametrize("review", [REVIEW, NO_REVIEW])
def test_pair_require_both_fields_to_move_or_match_exactly(review):
    nested = {"temporal_coherence": pair() | review}
    expected = {"temporal_coherence": pair()} | review
    check_recovery("pair", json.dumps(nested), "pair_nested_review", expected)
    redundant = json.dumps(nested | review)
    check_recovery("pair", redundant, "pair_redundant_review", expected)


@pytest.mark.parametrize(
    "inner, outer",
    [
        (REVIEW, NO_REVIEW),
        (REVIEW, REVIEW | {"review_reason": "Another reason."}),
        ({"review_flag": True}, REVIEW),
        (REVIEW, {"review_reason": "Check the source."}),
        (NO_REVIEW | {"review_flag": 0}, NO_REVIEW),
        (REVIEW | {"review_flag": 1}, REVIEW),
        (NO_REVIEW | {"review_reason": "Mismatch."}, {}),
        (NO_REVIEW | {"extra": "unknown"}, {}),
        (NO_REVIEW, {"other": 1}),
    ],
)
def test_reject_conflicts_partial_fields_and_unexpected_keys(inner, outer):
    raw = json.dumps({"temporal_coherence": pair() | inner} | outer)
    assert recover("pair", ITEM, raw) is None


@pytest.mark.parametrize("score", ["4", 4.0, True, 6, None])
def test_do_not_change_scores(score):
    fields = single()
    fields["plausibility"]["score"] = score
    raw = json.dumps(fields) + "," + json.dumps(NO_REVIEW)[1:]
    assert recover("single", ITEM, raw) is None
    raw = json.dumps({"temporal_coherence": pair() | NO_REVIEW | {"score": score}})
    assert recover("pair", ITEM, raw) is None


def test_do_not_change_invalid_excerpts_even_with_a_recoverable_structure():
    fields = single()
    fields["faithfulness"]["quote"] = "Before."
    raw = json.dumps(fields) + "," + json.dumps(NO_REVIEW)[1:]
    assert recover("single", ITEM, raw) is None
    wrong = pair() | {"end_quote": "Before."}
    for obj in (
        {"temporal_coherence": wrong} | NO_REVIEW,
        {"temporal_coherence": wrong | NO_REVIEW},
    ):
        assert recover("pair", ITEM, json.dumps(obj)) is None


def test_reject_duplicate_keys_before_any_object_collapses_them():
    single_raw = json.dumps(single()) + "," + json.dumps(NO_REVIEW)[1:]
    pair_raw = json.dumps({"temporal_coherence": pair() | NO_REVIEW} | NO_REVIEW)
    for task, raw in (("single", single_raw), ("pair", pair_raw)):
        for key in ('"score"', '"review_flag"'):
            duplicate = raw.replace(key, key + ": 1, " + key, 1)
            assert recover(task, ITEM, duplicate) is None
    duplicate = pair_raw[:-1] + r', "review_\u0066lag": false}'
    assert recover("pair", ITEM, duplicate) is None


def test_no_general_json_rewriting_or_truncation_repair():
    tail = "," + json.dumps(NO_REVIEW)[1:]
    raw = json.dumps(single()) + tail
    valid = json.dumps(single() | NO_REVIEW)
    early = valid.replace('}, "plausibility"', '}}, "plausibility"')
    for text in (
        raw[:-1],
        raw + "}",
        raw + " trailing",
        raw + raw,
        early,
        json.dumps(single()) + "}" + tail,
        "```json\n" + raw + "\n```",
        json.dumps(single()) + ',"review_reason":null,"review_flag":false}',
    ):
        assert recover("single", ITEM, text) is None
    misplaced = json.dumps({"temporal_coherence": pair() | REVIEW})
    for text in (misplaced[:-1], misplaced + "}", "[]", "null", "", None):
        assert recover("pair", ITEM, text) is None
    assert recover("other", ITEM, misplaced) is None

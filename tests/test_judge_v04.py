"""Regression checks for the exact messages and the strict v0.4 response format."""

import copy
import json

import pytest

from village.evaluation import judge_v04 as judge


def example():
    def sample(text):
        return {
            "messages": [
                {"role": "user", "content": "Visible evidence.", "model": "secret"}
            ],
            "response": {
                "answer": text,
                "emotion": "neutral",
                "because_memory_ids": ["bad"],
            },
            "sample_id": "secret",
        }

    return {"id": "private", "start": sample("Before."), "end": sample("After.")}


def test_two_standalone_prompts_with_no_score_strings_or_examples():
    texts = judge.prompts()
    assert set(texts) == {"single", "pair"}
    for task, text in texts.items():
        assert "unquoted JSON integer" in text
        assert "review_reason" in text and "review_flag" in text
        assert '"score"' not in text and "<integer" not in text
        assert "Baseline procedure" not in text and "v0.3" not in text
        assert ("temporal_coherence" in text) == (task == "pair")
        assert ("character_consistency" in text) == (task == "single")
        assert "Simon" not in text and "Theobald" not in text
    assert "same concern" in texts["pair"]
    assert "independent" in texts["single"]


def test_only_show_the_evidence_for_the_assigned_pass():
    case = example()
    old = copy.deepcopy(case)
    for task in ("single", "pair"):
        messages = judge.messages(case, task)
        assert [m["role"] for m in messages] == ["system", "user"]
        assert messages[0]["content"] == judge.prompts()[task]
        wire = messages[1]["content"]
        assert all(s not in wire for s in ("secret", "private", "because_memory_ids"))
        assert ("Before." in wire) == (task == "pair")
        assert "After." in wire and "Visible evidence." in wire
        if task == "pair":
            assert list(json.loads(wire)) == ["start", "end"]
    assert old == case
    with pytest.raises(ValueError):
        judge.messages(case, "start")


def pair(score):
    return dict(
        temporal_coherence=dict(
            score=score,
            start_quote="Before.",
            end_quote="After.",
            reason="Both positions fit the evidence.",
        ),
        review_flag=False,
        review_reason=None,
    )


@pytest.mark.parametrize("score", ["1", "2", "3", "4", "5", 3.0, True, 0, 6, None])
def test_reject_quoted_numbers_and_other_wrong_types(score):
    with pytest.raises(ValueError):
        judge.validate_decision("pair", example(), json.dumps(pair(score)))


def test_strict_examples_and_invalid_provenance():
    for score in range(1, 6):
        assert judge.validate_decision(
            "pair", example(), json.dumps(pair(score))
        ) == pair(score)
    wrong = pair(5)
    wrong["temporal_coherence"]["end_quote"] = "Before."
    with pytest.raises(ValueError):
        judge.validate_decision("pair", example(), json.dumps(wrong))
    duplicated = json.dumps(pair(3)).replace('"score": 3', '"score": "3", "score": 3')
    with pytest.raises(ValueError):
        judge.validate_decision("pair", example(), duplicated)
    field = dict(score=4, quote="After.", reason="Natural reply.")
    end = dict(
        faithfulness=field,
        plausibility=field,
        character_consistency=field,
        review_flag=False,
        review_reason=None,
    )
    assert judge.validate_decision("single", example(), json.dumps(end)) == end
    with pytest.raises(ValueError):
        judge.validate_decision("single", example(), json.dumps(end | {"overall": 4}))
    field["quote"] = "Before."
    with pytest.raises(ValueError):
        judge.validate_decision("single", example(), json.dumps(end))

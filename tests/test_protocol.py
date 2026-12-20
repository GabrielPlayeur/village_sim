"""Synthetic checks for the interview judge's wire format and validation rules."""

import hashlib
import json

import pytest

from village.evaluation import protocol


def interview(answer):
    return {
        "sample_id": "private",
        "messages": [{"role": "user", "content": "At dawn.", "model": "hidden"}],
        "response": {"answer": answer, "emotion": "calm", "because_memory_ids": [1]},
    }


def test_blinding_and_request_hash():
    sample = protocol._blind(interview("It’s dawn."))
    assert sample == {
        "messages": [{"role": "user", "content": "At dawn."}],
        "response": {"answer": "It’s dawn.", "emotion": "calm"},
    }
    expected = '{"a": "It’s dawn.", "b": 2}'.encode("utf-8")
    actual = protocol.digest({"b": 2, "a": "It’s dawn."})
    assert actual == hashlib.sha256(expected).hexdigest()
    with pytest.raises(ValueError):
        protocol.digest({"bad": float("nan")})


def test_single_accepts_exact_quotes_and_rejects_invalid_fields():
    item = protocol._blind(interview("I woke up."))
    quotes = ("At dawn", "I woke", "up.")
    fields = {
        axis: dict(score=4, quote=quote, reason="Consistent with the account.")
        for axis, quote in zip(protocol.AXES[:3], quotes, strict=True)
    }
    result = dict(**fields, review_flag=False, review_reason=None)
    assert protocol.validate_output("single", item, json.dumps(result)) == result
    for change in ({"review_flag": 0}, {"review_flag": True}, {"extra": 1}):
        with pytest.raises(ValueError):
            protocol.validate_output("single", item, json.dumps(result | change))
    axis = fields["faithfulness"]
    for field, value in (
        ("score", "4"),
        ("score", True),
        ("score", 4.0),
        ("score", 0),
        ("score", 6),
        ("quote", "calm"),
        ("quote", "dawn.I woke"),
        ("reason", " "),
        ("extra", 1),
    ):
        changed = result | {"faithfulness": axis | {field: value}}
        with pytest.raises(ValueError):
            protocol.validate_output("single", item, json.dumps(changed))


def test_pair_quotes_must_come_from_the_corresponding_spoken_answers():
    pair = {"start": interview("Before."), "end": interview("After.")}
    axis = dict(score=3, start_quote="Before", end_quote="After", reason="Ambiguous.")
    result = dict(
        temporal_coherence=axis, review_flag=True, review_reason="Check timing."
    )
    assert protocol.validate_output("pair", pair, json.dumps(result)) == result
    for quote in ("Before", "At dawn", "After!", " "):
        axis["end_quote"] = quote
        with pytest.raises(ValueError):
            protocol.validate_output("pair", pair, json.dumps(result))

"""Small, deterministic checks for the offline interview diagnostics."""

import pytest

from village.evaluation.diagnostics import citation_audit, distance, sampling_baseline


def export():
    samples, meta, pairs = {}, {}, []
    for i, answer in enumerate(["bread", "coin", "bread", "guard"]):
        phase = "start" if i < 2 else "end"
        samples[i] = dict(messages=["shared"], response={"answer": answer})
        meta[i] = dict(
            model="A",
            seed=i % 2 + 1,
            phase=phase,
            event="event",
            question_id="q",
            npc="ida",
            valid=True,
            retry_count=0,
            served_model="A",
            temperature=0.7,
            settings_sha256="s",
        )
    for kind, left, right in [
        ("start_end", 0, 2),
        ("start_end", 1, 3),
        ("start_start", 0, 1),
    ]:
        pairs.append(
            dict(
                kind=kind,
                left_id=left,
                right_id=right,
                same_prompt="True",
                retry_free="True",
                both_valid="True",
            )
        )
    return samples, meta, pairs


def test_jaccard_and_equal_seed_weights():
    assert distance("the", "and") == 0
    assert distance("the bread", "bread") == 0
    assert distance("coin", "silver coin") == 0.5
    samples, meta, pairs = export()
    result = sampling_baseline(samples, meta, pairs[::-1])
    assert result[0] == dict(model="A", conditions=1, start_start=1.0, start_end=0.5)
    assert result[-1]["model"] == "ALL"


@pytest.mark.parametrize("case", ["end_retry", "missing_end", "different", "invalid"])
def test_controls_require_both_complete_trajectories(case):
    samples, meta, pairs = export()
    if case == "end_retry":
        meta[3]["retry_count"] = 1
        pairs[1]["retry_free"] = "False"
    if case == "missing_end":
        pairs.pop(0)
    if case == "different":
        samples[1]["messages"] = ["other"]
        pairs[-1]["same_prompt"] = "False"
    if case == "invalid":
        meta[2]["valid"] = False
        pairs[0]["both_valid"] = "False"
    assert sampling_baseline(samples, meta, pairs) == []


def test_repeated_or_misaligned_pairs_are_rejected():
    s, m, p = export()
    with pytest.raises(ValueError):
        sampling_baseline(s, m, p + [p[-1]])
    m[2]["seed"] = 2
    with pytest.raises(ValueError):
        sampling_baseline(s, m, p)


def citations():
    ids = [["m1", "m1", "x", "x"], [], ["z"], ["m1"]]
    samples = {
        i: dict(response=dict(because_memory_ids=values))
        for i, values in enumerate(ids)
    }
    meta = {
        i: dict(
            model="A",
            phase="end",
            valid=True,
            visible_memory_ids=["m1"] if i in (0, 3) else [],
            because_memory_ids=["m1"] if i in (0, 3) else [],
            dropped={"unknown_memory": count} if count else {},
        )
        for i, count in enumerate([2, 0, 1, 0])
    }
    return samples, meta


def test_answer_and_id_units_and_overlapping_groups():
    model, pooled = citation_audit(*citations())
    assert model["answers"] == 4 and model["with_visible"] == 2
    assert model["with_kept"] == 2 and model["with_unknown"] == 2
    assert model["mixed"] == 1 and model["without_visible_with_unknown"] == 1
    assert model["unknown_ids"] == 3 and model["raw_ids"] == 6
    assert model["unknown_answer_rate"] == 0.5
    assert model["with_citations"] == 3
    assert pooled == dict(model, model="ALL")


def test_missing_citations_have_no_id_rate():
    s, m = citations()
    m[1]["phase"] = "start"
    start = next(r for r in citation_audit(s, m) if r["phase"] == "start")
    assert start["unknown_id_rate"] is None and start["unknown_answer_rate"] == 0


def test_inconsistent_provenance_fails():
    s, m = citations()
    m[0]["dropped"]["unknown_memory"] = 1
    with pytest.raises(ValueError):
        citation_audit(s, m)

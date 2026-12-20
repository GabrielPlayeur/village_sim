"""Regression checks for the released scores and missing-data policy."""

import csv
import json
from hashlib import sha256

import pytest

from village.evaluation.protocol import ROOT, digest
from village.evaluation.ratings import COLUMNS, read_ratings, summaries


def test_archived_scores_reproduce_every_table():
    folder = ROOT / "evaluation/results"
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    path = folder / "ratings.csv"
    assert sha256(path.read_bytes()).hexdigest() == manifest["ratings_sha256"]
    rows = read_ratings(path)
    assert len(rows) == 2520
    assert sum(not r["retry_free"] for r in rows) == 11
    output = summaries(rows)
    assert len(output["by_scenario_seed"]) == 4
    assert len(output["strict"]["by_model"]) == 9
    assert digest(output) == manifest["summary_sha256"]


def example(model):
    return dict(
        model=model,
        event="coin",
        seed=1,
        npc="mabel",
        question_id="trust",
        retry_free=True,
        single_status="ok",
        single_rule="",
        pair_status="ok",
        pair_rule="",
        faithfulness=4,
        character_consistency=5,
        plausibility=3,
        temporal_coherence=3,
    )


def table(tmp_path, *rows):
    path = tmp_path / "scores.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return read_ratings(path)


def test_independent_denominators_and_no_imputation(tmp_path):
    key = "Qwen3.5-2B-v1"
    base = example("Qwen3.5-2B-base")
    v1 = dict(
        example(key),
        pair_status="invalid_format",
        pair_rule="pair_nested_review",
        temporal_coherence=5,
        faithfulness=3,
        retry_free=False,
    )
    data = summaries(table(tmp_path, base, v1))
    strict = data["strict"]["v1_minus_base"][key]["axes"]
    assert strict["temporal_coherence"]["n"] == 0
    assert strict["faithfulness"]["mean_delta"] == -1
    assert key not in data["retry_free"]["by_model"]
    recovered = data["recovered"]["v1_minus_base"][key]["axes"]
    assert recovered["temporal_coherence"]["mean_delta"] == 2
    missing = dict(v1, pair_status="invalid_quote", pair_rule="", temporal_coherence="")
    data = summaries(table(tmp_path, base, missing))
    assert data["recovered"]["by_model"][key]["temporal_coherence"]["mean"] is None


@pytest.mark.parametrize(
    "changes",
    [
        dict(single_status="invalid_quote"),
        dict(single_status="invalid_format"),
        dict(single_rule="single_extra_brace"),
        dict(temporal_coherence=6),
        dict(pair_status="invalid_format", pair_rule="single_extra_brace"),
        dict(faithfulness=""),
        dict(retry_free="no"),
        dict(plausibility=1.5),
        dict(
            pair_status="invalid_format",
            pair_rule="pair_nested_review",
            temporal_coherence="",
        ),
    ],
)
def test_reject_inconsistent_rows(tmp_path, changes):
    with pytest.raises(ValueError):
        table(tmp_path, dict(example("Qwen3.5-2B-v1"), **changes))

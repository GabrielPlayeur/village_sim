"""Shared input, output and integrity checks for the interview judge."""

import csv
import hashlib
import json
from pathlib import Path
from typing import Annotated, Self
from uuid import uuid4

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[3]
STUDENTS = tuple(
    f"Qwen3.5-{size}B-{version}"
    for size in ("0.8", "2", "4", "9")
    for version in ("base", "v1")
)
TEACHER = "qwen3.6-35b-a3b"
_SINGLE_AXES = ("faithfulness", "character_consistency", "plausibility")
AXES = (*_SINGLE_AXES, "temporal_coherence")


def digest(value: object) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(text.encode()).hexdigest()


def save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(f".{uuid4().hex}.tmp")
    temp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", "utf-8"
    )
    temp.replace(path)


def _read_index(path: Path) -> dict[str, dict]:
    with path.open(encoding="utf-8") as source:
        result = {}
        for line in source:
            row = json.loads(line)
            key = row["sample_id"]
            if key in result:
                raise ValueError(f"duplicate ID in {path.name}")
            result[key] = row
        return result


def _read_export(data: Path):
    hashes = json.loads((data / "stats.json").read_text("utf-8"))["sha256"]
    for name in ("samples.jsonl", "metadata.jsonl", "pairs.csv"):
        with (data / name).open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != hashes.get(name):
                raise ValueError(f"{name} digest differs from stats.json")
    samples = _read_index(data / "samples.jsonl")
    meta = _read_index(data / "metadata.jsonl")
    if samples.keys() != meta.keys():
        raise ValueError("sample and metadata IDs differ")
    with (data / "pairs.csv").open(encoding="utf-8", newline="") as file:
        pairs = list(csv.DictReader(file))
    return hashes, samples, meta, pairs


def _blind(sample: dict) -> dict:
    return {
        "messages": [
            {"role": m["role"], "content": m["content"]} for m in sample["messages"]
        ],
        "response": {k: sample["response"][k] for k in ("answer", "emotion")},
    }


def _nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("expected nonblank text")
    return value


Text = Annotated[str, AfterValidator(_nonblank)]
Score = Annotated[int, Field(ge=1, le=5)]


class _StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class _Decision(_StrictModel):
    review_flag: bool
    review_reason: Text | None

    @model_validator(mode="after")
    def check_review(self) -> Self:
        if self.review_flag != (self.review_reason is not None):
            raise ValueError("review_reason is required exactly when flagged")
        return self


class _Axis(_StrictModel):
    score: Score
    quote: Text
    reason: Text


class _TemporalCoherence(_StrictModel):
    score: Score
    start_quote: Text
    end_quote: Text
    reason: Text


class _SingleDecision(_Decision):
    faithfulness: _Axis
    character_consistency: _Axis
    plausibility: _Axis


class _PairDecision(_Decision):
    temporal_coherence: _TemporalCoherence


def _check_quote(quote: str, passages: list[str], field: str) -> None:
    if not any(quote in passage for passage in passages):
        raise ValueError(f"{field} must be an exact excerpt from the supplied text")


def _passages(item: dict) -> list[str]:
    answer = item["response"]["answer"]
    if not answer.strip():
        raise ValueError("empty interview answer")
    return [m["content"] for m in item["messages"]] + [answer]


def validate_output(task: str, payload: dict, raw: str) -> dict:
    """Check the JSON contract and excerpt provenance, leaving meaning to the judge."""
    try:
        if task == "single":
            decision = _SingleDecision.model_validate_json(raw)
            passages = _passages(payload)
            for field in _SINGLE_AXES:
                _check_quote(getattr(decision, field).quote, passages, field)
        elif task == "pair":
            decision = _PairDecision.model_validate_json(raw)
            for side in ("start", "end"):
                field = f"{side}_quote"
                quote = getattr(decision.temporal_coherence, field)
                # Only the answer, the last passage, can show the NPC's position.
                answer = _passages(payload[side])[-1]
                _check_quote(quote, [answer], field)
        else:
            raise ValueError(f"unknown judge task: {task}")
    except (AttributeError, IndexError, KeyError, TypeError) as error:
        raise ValueError("malformed interview payload") from error
    return decision.model_dump()

"""Build the published v0.4 interview prompts without contacting a model."""

import json
from pathlib import Path

from village.evaluation.protocol import ROOT, _blind, validate_output

RUBRIC = ROOT / "evaluation/interview_judge_v0_4.md"


def prompts(path: Path = RUBRIC) -> dict[str, str]:
    """Both passes are exact Markdown excerpts, with no hidden suffix."""
    text = path.read_text(encoding="utf-8")
    headings = (
        "\n## Shared instructions\n",
        "\n## Pass 1 · End interview\n",
        "\n## Pass 2 · Start–end comparison\n",
        "\n## Baseline procedure\n",
    )
    if any(text.count(h) != 1 for h in headings):
        raise ValueError("missing or duplicate v0.4 prompt heading")
    shared, one, two, end = (text.index(h) + 1 for h in headings)
    if not shared < one < two < end:
        raise ValueError("unexpected v0.4 section order")
    return {
        "single": text[shared:two].rstrip() + "\n",
        "pair": (text[shared:one] + text[two:end]).rstrip() + "\n",
    }


def _payload(item: dict, task: str) -> dict:
    if task == "single":
        return _blind(item["end"])
    if task == "pair":
        return {side: _blind(item[side]) for side in ("start", "end")}
    raise ValueError(f"unknown interview pass: {task}")


def messages(item: dict, task: str) -> list[dict]:
    """Return a fresh two-message conversation for exactly one pass."""
    content = json.dumps(
        _payload(item, task), ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    return [
        {"role": "system", "content": prompts()[task]},
        {"role": "user", "content": content},
    ]


def _unique_object(entries: list[tuple]) -> dict:
    obj = dict(entries)
    if len(obj) != len(entries):
        raise ValueError("duplicate JSON key in judge response")
    return obj


def validate_decision(task: str, item: dict, raw: str) -> dict:
    """Keep the original numeric and excerpt checks, rejecting duplicate keys too."""
    json.loads(raw, object_pairs_hook=_unique_object)
    return validate_output(task, _payload(item, task), raw)

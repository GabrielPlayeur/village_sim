"""Conservative structural recovery for completed v0.4 interview decisions."""

import json
import re

from village.evaluation import judge_v04
from village.evaluation.protocol import _SINGLE_AXES

_REVIEW = ("review_flag", "review_reason")


def _single(raw: str) -> tuple[str, str] | None:
    # Locate the actual root close, never a brace inside a quoted excerpt or reason.
    start = len(raw) - len(raw.lstrip(" \t\r\n"))
    decoder = json.JSONDecoder(object_pairs_hook=judge_v04._unique_object)
    obj, end = decoder.raw_decode(raw, start)
    if not isinstance(obj, dict) or set(obj) != set(_SINGLE_AXES):
        return None
    if not re.match(r'\s*,\s*"review_flag"\s*:', raw[end:]):
        return None
    return "single_extra_brace", raw[: end - 1] + raw[end:]


def _pair(raw: str) -> tuple[str, str] | None:
    obj = json.loads(raw, object_pairs_hook=judge_v04._unique_object)
    axis = obj.get("temporal_coherence") if isinstance(obj, dict) else None
    if not isinstance(axis, dict) or not all(k in axis for k in _REVIEW):
        return None
    review = {k: axis.pop(k) for k in _REVIEW}
    if set(obj) == {"temporal_coherence"}:
        obj.update(review)
        rule = "pair_nested_review"
    elif set(obj) == {"temporal_coherence", *_REVIEW}:
        # Python compares False == 0 and True == 1. Require matching JSON types.
        if any(type(obj[k]) is not type(v) or obj[k] != v for k, v in review.items()):
            return None
        rule = "pair_redundant_review"
    else:
        return None
    return rule, json.dumps(obj, allow_nan=False)


def recover(task: str, item: dict, raw: str) -> dict | None:
    """Return a validated decision only for one known defect in a complete reply."""
    if not isinstance(raw, str) or task not in ("single", "pair"):
        return None
    try:
        candidate = _single(raw) if task == "single" else _pair(raw)
        if candidate is None:
            return None
        rule, fixed = candidate
        decision = judge_v04.validate_decision(task, item, fixed)
    except (ValueError, RecursionError, KeyError, TypeError):
        return None
    return {"rule": rule, "decision": decision}

"""Turn raw model text into a validated output."""

import json
import re

from pydantic import BaseModel, ValidationError

from village.models.llm_io import OUTPUT_MODELS


def parse_output(task: str, raw: str) -> tuple[BaseModel | None, str | None]:
    """Return (output, None) or (None, error type: "invalid_json" or "invalid_schema")."""
    try:
        data = json.loads(_extract_json(raw))
    except json.JSONDecodeError:
        return None, "invalid_json"
    try:
        return OUTPUT_MODELS[task].model_validate(data), None
    except ValidationError:
        return None, "invalid_schema"


def _extract_json(raw: str) -> str:
    """Drop thinking blocks and anything around the outermost braces."""
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text

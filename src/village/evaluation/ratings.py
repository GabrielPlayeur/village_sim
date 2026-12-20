"""Read the released ratings, preserving missing passes and recovery provenance."""

import csv
from pathlib import Path

from village.evaluation.judge_v04_summary import summarize
from village.evaluation.protocol import AXES

CONDITION = ("model", "event", "seed", "npc", "question_id", "retry_free")
TASK_AXES = {"single": AXES[:3], "pair": AXES[3:]}
RULES = {
    "single": {"single_extra_brace"},
    "pair": {"pair_nested_review", "pair_redundant_review"},
}
COLUMNS = (
    *CONDITION,
    "single_status",
    "single_rule",
    *AXES[:3],
    "pair_status",
    "pair_rule",
    *AXES[3:],
)


def _read_pass(row, task):
    status = row[f"{task}_status"]
    rule = row[f"{task}_rule"]
    if status not in {"ok", "invalid_format", "invalid_quote", "error"}:
        raise ValueError(f"invalid {task} status")
    if rule and (rule not in RULES[task] or status != "invalid_format"):
        raise ValueError(f"invalid {task} recovery")
    usable = status == "ok" or bool(rule)
    for field in TASK_AXES[task]:
        value = row[field]
        if (usable and value not in {"1", "2", "3", "4", "5"}) or (
            not usable and value
        ):
            raise ValueError(f"score disagrees with status for {field}")
        row[field] = int(value) if usable else None


def read_ratings(path: Path) -> list[dict]:
    """Only import scores with a complete pass, either original or recovered."""
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != list(COLUMNS):
            raise ValueError("unexpected ratings header")
        records = []
        for row in reader:
            if (
                None in row
                or None in row.values()
                or row["retry_free"] not in {"True", "False"}
            ):
                raise ValueError(f"malformed rating on line {reader.line_num}")
            row["seed"] = int(row["seed"])
            row["retry_free"] = row["retry_free"] == "True"
            for task in TASK_AXES:
                _read_pass(row, task)
            records.append(row)
    if not records:
        raise ValueError("empty ratings file")
    return records


def extract(record, allow_recovery):
    """Set a whole invalid pass to missing. Keep the other pass independently."""
    row = {k: record[k] for k in CONDITION}
    for task, axes in TASK_AXES.items():
        usable = record[f"{task}_status"] == "ok" or (
            allow_recovery and record[f"{task}_rule"]
        )
        row.update({k: record[k] if usable else None for k in axes})
    return row


def summaries(records):
    strict = [extract(r, False) for r in records]
    recovered = [extract(r, True) for r in records]
    groups = sorted(set((r["event"], r["seed"]) for r in strict))
    return {
        "strict": summarize(strict),
        "recovered": summarize(recovered),
        "retry_free": summarize([r for r in strict if r["retry_free"]]),
        "by_scenario_seed": [
            {
                "event": event,
                "seed": seed,
                "strict": summarize(
                    [r for r in strict if (r["event"], r["seed"]) == (event, seed)]
                ),
            }
            for event, seed in groups
        ],
    }

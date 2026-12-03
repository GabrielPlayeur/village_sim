"""Build the fine-tuning dataset from teacher runs: render, filter, split, count.

Example: python scripts/build_dataset.py runs/2026* --out data/v1

Writes train.jsonl, val.jsonl and stats.json in --out. Each line is a chat example in the
student's prompt style (short by default), as scripts/rerender.py makes it, plus the event
it comes from:

    {"run", "event", "call_id", "task", "npc", "tick", "outcome", "messages"}

Filters, each counted in stats.json under "dropped":
- invalid: the model's answer could not be parsed (the engine used a fallback);
- illegal: a decide answer whose action broke the rules (the engine imposed a rest);
- empty: a summary or a finding with no text, or a line with no words;
- repeated_line: a speak answer that repeats a line already said in that conversation;
- duplicate: the same messages, answer included, already kept;
- too_long: longer than --max-tokens (estimated at 4 characters per token).

The split is by event: all the calls of one event go to the same side, so validation
measures villages the student never saw. The events of validation are chosen by a hash of
their name, so the same events always land there. Pilot runs and runs of test events are
refused, as in rerender.py.
"""

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any, get_args

from rerender import _outcomes, is_pilot_run, is_test_run, rerender_call

from village.models.content import PromptStyle
from village.models.llm_io import Task
from village.models.records import CallRecord

CHARS_PER_TOKEN = 4  # shortcut: no tokenizer here; check real lengths when training


def examples_of_run(
    run_dir: Path,
    style: PromptStyle,
    max_tokens: int,
    dropped: Counter[str],
    tasks: tuple[str, ...] = get_args(Task),
) -> list[dict[str, Any]]:
    """The examples of one run that pass the filters; counts the others in `dropped`."""
    config = json.loads((run_dir / "config.json").read_text("utf-8"))
    outcomes = _outcomes(run_dir)
    kept = []
    with (run_dir / "calls.jsonl").open(encoding="utf-8") as lines:
        for line in lines:
            record = CallRecord.model_validate_json(line)
            if record.task not in tasks:
                continue
            outcome = outcomes.get(record.call_id)
            reason = rejection(record, outcome)
            if reason is not None:
                dropped[reason] += 1
                continue
            messages = rerender_call(record, style)
            if length(messages) > max_tokens:
                dropped["too_long"] += 1
                continue
            kept.append(
                {
                    "run": run_dir.name,
                    "event": config["scenario"]["name"],
                    "call_id": record.call_id,
                    "task": record.task,
                    "npc": record.npc,
                    "tick": record.tick,
                    "outcome": outcome,
                    "messages": messages,
                }
            )
    return kept


def rejection(record: CallRecord, outcome: str | None) -> str | None:
    """Why a call must not be learned from, or None."""
    if not record.valid:
        return "invalid"
    if record.task == "decide" and outcome == "illegal":
        return "illegal"
    output = record.parsed_output
    if record.task == "summarize" and not output["summary"].strip():
        return "empty"
    if record.task == "narrate" and not output["finding"].strip():
        return "empty"
    if record.task == "speak":
        said = output["utterance"].strip()
        if not said:
            return "empty"
        earlier = [line["text"].strip() for line in record.context["transcript"]]
        if said in earlier:
            return "repeated_line"
    return None


def length(messages: list[dict[str, str]]) -> int:
    """Estimated tokens of a whole example."""
    return sum(len(message["content"]) for message in messages) // CHARS_PER_TOKEN


def split_events(events: list[str], val_share: float) -> set[str]:
    """The events kept for validation: at least one as soon as there are two."""
    if len(events) < 2:
        return set()
    ranked = sorted(events, key=lambda e: hashlib.sha256(e.encode()).hexdigest())
    return set(ranked[: max(1, math.floor(val_share * len(events)))])


def stats(examples: list[dict[str, Any]]) -> dict[str, Any]:
    """Examples and estimated tokens per task."""
    result: dict[str, Any] = {}
    for task in sorted({e["task"] for e in examples}):
        sizes = [length(e["messages"]) for e in examples if e["task"] == task]
        result[task] = {
            "examples": len(sizes),
            "mean_tokens": round(sum(sizes) / len(sizes)),
            "max_tokens": max(sizes),
        }
    return result


def build(
    runs: list[Path],
    out: Path,
    style: PromptStyle,
    val_share: float,
    max_tokens: int,
    tasks: tuple[str, ...] = get_args(Task),
) -> dict[str, Any]:
    """Write train.jsonl, val.jsonl and stats.json; return the stats."""
    dropped: Counter[str] = Counter()
    examples, seen = [], set()
    for run in runs:
        for example in examples_of_run(run, style, max_tokens, dropped, tasks):
            key = json.dumps(example["messages"], ensure_ascii=False)
            if key in seen:
                dropped["duplicate"] += 1
                continue
            seen.add(key)
            examples.append(example)
    events = sorted({e["event"] for e in examples})
    val_events = split_events(events, val_share)
    sides = {
        "train": [e for e in examples if e["event"] not in val_events],
        "val": [e for e in examples if e["event"] in val_events],
    }
    out.mkdir(parents=True, exist_ok=True)
    for side, chosen in sides.items():
        with (out / f"{side}.jsonl").open("w", encoding="utf-8") as file:
            for example in chosen:
                file.write(json.dumps(example, ensure_ascii=False) + "\n")
    report = {
        "style": style,
        "runs": [run.name for run in runs],
        "events": {
            "train": sorted(set(events) - val_events),
            "val": sorted(val_events),
        },
        "dropped": dict(dropped),
        "train": stats(sides["train"]),
        "val": stats(sides["val"]),
    }
    (out / "stats.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> None:
    """Build the dataset of the given runs."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path, nargs="+", help="run folders")
    parser.add_argument("--out", type=Path, required=True, help="output folder")
    parser.add_argument("--style", choices=get_args(PromptStyle), default="short")
    parser.add_argument("--val-share", type=float, default=0.1)
    parser.add_argument("--max-tokens", type=int, default=4096)
    parser.add_argument(
        "--tasks",
        nargs="+",
        choices=get_args(Task),
        default=get_args(Task),
        help="tasks to learn (default: all; narrate may be left to a bigger model)",
    )
    parser.add_argument(
        "--allow-test", action="store_true", help="accept runs of test events"
    )
    args = parser.parse_args(argv)
    pilots = [run.name for run in args.runs if is_pilot_run(run)]
    if pilots:
        parser.error(f"pilot runs are never training data: {pilots}")
    test_runs = [run.name for run in args.runs if is_test_run(run)]
    if test_runs and not args.allow_test:
        parser.error(f"runs of test events: {test_runs} (see --allow-test)")
    report = build(
        args.runs,
        args.out,
        args.style,
        args.val_share,
        args.max_tokens,
        tuple(args.tasks),
    )
    for side in ("train", "val"):
        counts = {task: s["examples"] for task, s in report[side].items()}
        print(f"{side}: {sum(counts.values())} examples {counts}")
    print(f"dropped: {report['dropped']}")
    print(f"written to {args.out}")


if __name__ == "__main__":
    main()

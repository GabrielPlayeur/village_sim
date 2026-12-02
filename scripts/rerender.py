"""Rebuild the prompts of logged calls in another style, as a chat dataset.

Example: python scripts/rerender.py runs/* --style short --out data/short.jsonl

Each output line is {"run", "call_id", "task", "npc", "tick", "outcome", "messages"}.
The last message is the model's answer. `outcome` is the fate of a `decide` action
("executed", "illegal", "conflict", "interrupted", "fallback"), or null for the other tasks.

Runs of test events are refused, so that held-out content stays out of the dataset. Pilot
runs (python -m village.run --pilot) are always refused: they are trials, not data.
"""

import argparse
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, get_args

from village.agents.prompts import render
from village.models.content import PromptStyle
from village.models.contexts import CONTEXT_MODELS
from village.models.llm_io import Task
from village.models.records import CallRecord


def rerender_call(record: CallRecord, style: PromptStyle) -> list[dict[str, str]]:
    """The chat messages of a call in the wanted style, with its answer."""
    context = CONTEXT_MODELS[record.task].model_validate(record.context)
    messages = [m.model_dump() for m in render(record.task, context, style)]
    answer = json.dumps(record.parsed_output, ensure_ascii=False)
    return messages + [{"role": "assistant", "content": answer}]


def rerender_run(
    run_dir: Path, style: PromptStyle, tasks: list[str], include_invalid: bool = False
) -> Iterator[dict[str, Any]]:
    """All examples of one run. Fallback outputs are skipped unless asked for."""
    outcomes = _outcomes(run_dir)
    with (run_dir / "calls.jsonl").open(encoding="utf-8") as lines:
        for line in lines:
            record = CallRecord.model_validate_json(line)
            if record.task not in tasks or not (record.valid or include_invalid):
                continue
            yield {
                "run": run_dir.name,
                "call_id": record.call_id,
                "task": record.task,
                "npc": record.npc,
                "tick": record.tick,
                "outcome": outcomes.get(record.call_id),
                "messages": rerender_call(record, style),
            }


def _outcomes(run_dir: Path) -> dict[str, str]:
    """Call id of each decision -> what became of its action."""
    with (run_dir / "events.jsonl").open(encoding="utf-8") as lines:
        events = [json.loads(line) for line in lines]
    return {
        event["payload"]["call_id"]: event["payload"]["outcome"]
        for event in events
        # An action agreed in a conversation points to the speak line that agreed it.
        if event["type"] == "action" and event["payload"]["reason"] != "agreed"
    }


def is_test_run(run_dir: Path) -> bool:
    """True if the run used an event of the test split."""
    config = json.loads((run_dir / "config.json").read_text("utf-8"))
    return config["village"]["split"] == "test"


def is_pilot_run(run_dir: Path) -> bool:
    """True for a trial run: started with --pilot, or kept in a pilot/ folder."""
    if "pilot" in run_dir.resolve().parts:
        return True
    options = json.loads((run_dir / "run.json").read_text("utf-8"))
    return options.get("pilot", False)


def main(argv: list[str] | None = None) -> None:
    """Write the examples of all given runs to one file."""
    tasks = get_args(Task)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path, nargs="+", help="run folders")
    parser.add_argument("--style", choices=get_args(PromptStyle), required=True)
    parser.add_argument("--task", choices=tasks, action="append", help="repeatable")
    parser.add_argument("--include-invalid", action="store_true")
    parser.add_argument(
        "--allow-test", action="store_true", help="accept runs of test events"
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    pilots = [run.name for run in args.runs if is_pilot_run(run)]
    if pilots:
        parser.error(f"pilot runs are never training data: {pilots}")
    test_runs = [run.name for run in args.runs if is_test_run(run)]
    if test_runs and not args.allow_test:
        parser.error(f"runs of test events: {test_runs} (see --allow-test)")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with args.out.open("w", encoding="utf-8") as out:
        for run in args.runs:
            for example in rerender_run(
                run, args.style, args.task or list(tasks), args.include_invalid
            ):
                out.write(json.dumps(example, ensure_ascii=False) + "\n")
                count += 1
    print(f"{count} examples written to {args.out}")


if __name__ == "__main__":
    main()

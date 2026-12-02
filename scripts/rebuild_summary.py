"""Rebuild summary.json of a run from its logs, without any LLM call.

Example:
  python scripts/rebuild_summary.py runs/pilot/<run>

For a run whose summary is missing or was computed by an older version of the metrics.
"""

import argparse
import json
from pathlib import Path

from village.llm.budget import Budget
from village.models.records import CallRecord, Event
from village.recording.run_dir import load_run_dir
from village.recording.summary import build_summary


def rebuild(run_dir: Path) -> Path:
    """Write summary.json again; returns its path."""
    _, options = load_run_dir(run_dir)
    with (run_dir / "events.jsonl").open(encoding="utf-8") as lines:
        events = [Event.model_validate_json(line) for line in lines]
    with (run_dir / "calls.jsonl").open(encoding="utf-8") as lines:
        calls = [CallRecord.model_validate_json(line) for line in lines]
    budget = Budget(options.limits)
    for call in calls:
        budget.add(call)
    summary = build_summary(events, calls)
    summary["usage"] = budget.report()
    path = run_dir / "summary.json"
    path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> None:
    """Rebuild the summary of each run given."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path, nargs="+")
    for run_dir in parser.parse_args(argv).runs:
        print(rebuild(run_dir))


if __name__ == "__main__":
    main()

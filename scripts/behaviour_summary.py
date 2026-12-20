"""How alive is the village of each model? One row per model, from the archived runs.

From the repository root, without any model:
    python scripts/runs_archive.py unpack
    python scripts/behaviour_summary.py        # writes evaluation/results/behaviour.csv

The interviews ask villagers what they think; this table looks at what they did. Shares are
pooled over the runs of a model: an imposed rest is the hour a villager loses when the model
asks for something the engine cannot do (unknown place or person, nobody to talk to...).
"""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from behaviour_report import _hours, _in_conversation

SETS = {"missing_coin": "*/*_missing_coin_*/", "edge": "edge/*/*_edge_*/"}
TEACHER = {"teacher", "qwen3.6-35b-a3b"}


def measure(run: Path) -> Counter[str]:
    """The counts of one run, ready to be added to those of the other runs."""
    with (run / "events.jsonl").open(encoding="utf-8") as lines:
        events = [json.loads(line) for line in lines]
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    if summary["status"] != "finished":
        raise ValueError(f"{run} is not finished")
    hours = _hours(events)
    waking = sum(hours.values())
    plans = summary["plans"]
    return Counter(
        runs=1,
        decisions=summary["decide_calls"]["total"],
        refused=sum(summary["illegal_actions"].values()),
        waking=waking,
        imposed=hours["imposed rest"],
        talking=_in_conversation(events) * waking,
        conversations=summary["conversations"]["count"],
        slots=plans["slots"],
        followed=plans["followed"],
        calls=sum(summary["llm_calls"].values()),
    )


def summarize(runs: Path) -> list[dict[str, Any]]:
    """One row per set of events and model."""
    rows = []
    for name, pattern in SETS.items():
        totals: dict[str, Counter[str]] = {}
        for run in sorted(runs.glob(pattern)):
            model = "Teacher" if run.parent.name in TEACHER else run.parent.name
            totals.setdefault(model, Counter()).update(measure(run))
        for model, t in sorted(totals.items()):
            rows.append(
                {
                    "events": name,
                    "model": model,
                    "runs": t["runs"],
                    "decisions": t["decisions"],
                    "refused_share": round(t["refused"] / t["decisions"], 3),
                    "imposed_rest_share": round(t["imposed"] / t["waking"], 3),
                    "conversations_per_run": round(t["conversations"] / t["runs"], 1),
                    "in_conversation_share": round(t["talking"] / t["waking"], 3),
                    "plan_adherence": round(t["followed"] / (t["slots"] or 1), 3),
                    "calls_per_run": round(t["calls"] / t["runs"]),
                }
            )
    return rows


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=Path, default=Path("runs/eval"))
    parser.add_argument(
        "--out", type=Path, default=Path("evaluation/results/behaviour.csv")
    )
    args = parser.parse_args(argv)
    rows = summarize(args.runs)
    if not rows:
        parser.error(f"no runs in {args.runs}: python scripts/runs_archive.py unpack")
    with args.out.open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(args.out.read_text(encoding="utf-8"), end="")


if __name__ == "__main__":
    main()

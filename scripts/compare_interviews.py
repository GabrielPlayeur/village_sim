"""Put side by side the interview answers of the same people in several runs.

Example, the same village in two stories (build_village.py --twin), interviewed after each:
  python -m village.interview runs/<run of rumor_4>
  python -m village.interview runs/<run of dragon_4_twin>
  python scripts/compare_interviews.py runs/<run of rumor_4> runs/<run of dragon_4_twin> \
      --out comparison.md

People are matched by slot (guard, villager_2...), so runs of different casts can be
compared too. For each question and person: the answer at the end of each run, and how far
apart the words are (0 the same, 1 nothing in common). Answers at the start are shown too:
they differ only by the situation, since nothing has happened yet.
"""

import argparse
import json
from itertools import combinations
from pathlib import Path
from statistics import mean

from village.agents.retrieval import keywords
from village.models.interview import Answer


class Run:
    """The answers of one interviewed run, by (question, slot, phase)."""

    def __init__(self, run_dir: Path, questions: str) -> None:
        config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
        self.name = config["scenario"]["name"]
        slots = {r["character"]: r["slot"] for r in config["village"]["residents"]}
        self.names = {slots[c["id"]]: c["name"] for c in config["characters"]}
        path = run_dir / "interviews" / questions / "answers.jsonl"
        if not path.exists():
            raise SystemExit(
                f"{path} is missing: run python -m village.interview first"
            )
        self.answers: dict[tuple[str, str, str], Answer] = {}
        self.questions: dict[str, str] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            answer = Answer.model_validate_json(line)
            self.answers[answer.question_id, slots[answer.npc], answer.phase] = answer
            self.questions.setdefault(answer.question_id, answer.question)


def distance(a: str, b: str) -> float:
    """Word distance between two answers."""
    x, y = keywords(a), keywords(b)
    return 1 - len(x & y) / len(x | y) if x | y else 0.0


def compare(runs: list[Run]) -> tuple[str, float | None]:
    """The Markdown page, and the mean distance between end answers."""
    header = " | ".join(run.name for run in runs)
    lines = [f"# Interviews compared: {header}", ""]
    distances: list[float] = []
    for question_id, question in runs[0].questions.items():
        lines += ["", f"## {question}", ""]
        lines += [f"| | {header} | distance |", "|---|" + "---|" * (len(runs) + 1)]
        for slot in runs[0].names:
            for phase in ("start", "end"):
                found = [run.answers.get((question_id, slot, phase)) for run in runs]
                texts = [a.answer if a and a.valid else "" for a in found]
                gaps = [distance(a, b) for a, b in combinations(texts, 2) if a and b]
                if phase == "end":
                    distances += gaps
                names = "/".join(dict.fromkeys(run.names[slot] for run in runs))
                cells = " | ".join(
                    " ".join(t.split()).replace("|", "\\|") for t in texts
                )
                gap = f"{mean(gaps):.2f}" if gaps else ""
                lines.append(f"| {names} ({phase}) | {cells} | {gap} |")
    overall = round(mean(distances), 3) if distances else None
    lines[1:1] = ["", f"Mean distance between end answers: {overall}"]
    return "\n".join(lines) + "\n", overall


def main(argv: list[str] | None = None) -> None:
    """Write or print the comparison."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path, nargs="+", help="interviewed run folders")
    parser.add_argument("--questions", default="default", help="questions file name")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if len(args.runs) < 2:
        parser.error("give at least two runs")
    page, overall = compare([Run(run, args.questions) for run in args.runs])
    if args.out:
        args.out.write_text(page, encoding="utf-8")
        print(f"Mean distance between end answers: {overall}. Read: {args.out}")
    else:
        print(page, end="")


if __name__ == "__main__":
    main()

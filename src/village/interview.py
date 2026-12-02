"""Interview the NPCs of a finished run: python -m village.interview runs/<run folder>

The model that spoke for the NPCs during the run answers for them. The answers are in
runs/<run folder>/interviews/<questions file>/. The logs of the run are never changed, and
the calls are kept apart from calls.jsonl, so they stay out of the training data.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from village.errors import ReplayMismatch, RunStopped
from village.interviews.questions import load_questions, load_states
from village.interviews.report import format_report, interview_metrics
from village.interviews.session import ask_all
from village.llm.budget import Budget
from village.llm.build import api_key, build_client
from village.llm.caller import LLMCaller
from village.llm.client import LLMClient
from village.models.content import ResolvedConfig
from village.models.interview import Answer, Question
from village.recording.call_log import CallLog
from village.recording.resume import recover_calls
from village.recording.run_dir import load_run_dir
from village.run import add_limit_options, build_limits

QUESTIONS = Path("config/interviews/default.yaml")


async def interview(
    run_dir: Path,
    folder: Path,
    questions: list[Question],
    config: ResolvedConfig,
    client: LLMClient,
    budget: Budget,
) -> dict:
    """Ask everything and write the results. Calls already logged are not made again."""
    states = load_states(run_dir, config)
    folder.mkdir(parents=True, exist_ok=True)
    log = CallLog(folder, recover_calls(folder))
    try:
        caller = LLMCaller({"interview": client}, log, budget)
        answers = await ask_all(config, states, questions, caller)
    finally:
        log.close()
    summary = {"model": _models(log), **interview_metrics(answers)}
    summary["usage"] = budget.report()
    _write(folder, answers, summary, format_report(answers, config, summary["model"]))
    return summary


def _models(log: CallLog) -> str:
    return ", ".join(sorted({call.served_model or call.model for call in log.records}))


def _write(folder: Path, answers: list[Answer], summary: dict, report: str) -> None:
    lines = "".join(answer.model_dump_json() + "\n" for answer in answers)
    (folder / "answers.jsonl").write_text(lines, encoding="utf-8")
    (folder / "report.md").write_text(report, encoding="utf-8")
    # Last, because it tells that the interview is complete.
    text = json.dumps(summary, indent=2)
    (folder / "summary.json").write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    """Interview the NPCs of one run."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", type=Path, help="a finished run folder")
    parser.add_argument("--questions", type=Path, default=QUESTIONS)
    add_limit_options(parser)
    args = parser.parse_args(argv)
    folder = args.run / "interviews" / args.questions.stem
    if (folder / "summary.json").exists():
        sys.exit(f"{folder} is complete. Rename it, or use another questions file.")
    try:
        config, options = load_run_dir(args.run)
        questions = load_questions(args.questions, config)
        client = build_client(
            options.tasks["speak"],
            options,
            api_key("speak", options.tasks["speak"].backend),
        )
        budget = Budget(build_limits(args, options.limits))
        run = interview(args.run, folder, questions, config, client, budget)
        summary = asyncio.run(run)
    except (ValueError, FileNotFoundError) as error:
        sys.exit(str(error))
    except RunStopped as stop:
        sys.exit(f"Stopped ({type(stop).__name__}): {stop}\nRun it again to continue.")
    except ReplayMismatch as error:
        sys.exit(f"{error}: the questions changed. Rename {folder} to start again.")
    print(
        f"{summary['answers']} answers, {summary['fallbacks']} without a usable output"
    )
    print(f"Change between start and end: {summary['change']['mean']}")
    print(f"Read: {folder / 'report.md'}")


if __name__ == "__main__":
    main()

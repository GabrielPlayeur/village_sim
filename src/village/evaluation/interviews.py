"""Validate one interview against the saved run and the question set."""

import json
from pathlib import Path
from typing import TypeVar

from village.agents.prompts import render
from village.agents.provenance import of_answer
from village.interviews.questions import load_questions
from village.interviews.report import interview_metrics
from village.llm.parsing import parse_output
from village.models.content import ResolvedConfig
from village.models.contexts import InterviewContext
from village.models.interview import Answer
from village.models.llm_io import InterviewOutput
from village.models.options import RunOptions
from village.models.records import CallRecord

Record = TypeVar("Record", Answer, CallRecord)


def _by_id(path: Path, schema: type[Record]) -> dict[str, Record]:
    records = {}
    with path.open(encoding="utf-8") as lines:
        for number, line in enumerate(lines, 1):
            try:
                row = schema.model_validate_json(line)
            except ValueError as error:
                raise ValueError(f"{path}:{number}: {error}") from error
            if row.call_id in records:
                raise ValueError(f"{path}:{number}: duplicate call_id {row.call_id}")
            records[row.call_id] = row
    return records


def _check_response(answer: Answer, call: CallRecord, ctx: InterviewContext) -> None:
    """Recover the model's citations before the engine drops unknown IDs."""
    output = InterviewOutput.model_validate(call.parsed_output)
    if call.valid:
        parsed, _ = parse_output("interview", call.raw_output)
        if parsed != output or not output.answer.strip():
            raise ValueError("invalid or empty raw output")
    if (call.valid, output.answer, output.emotion) != (
        answer.valid,
        answer.answer,
        answer.emotion,
    ):
        raise ValueError("answer differs from call output")

    shown = {memory.id for memory in ctx.memories}
    ids = output.because_memory_ids
    kept = list(dict.fromkeys(i for i in ids if i in shown))
    # An unknown ID counts each time it appears. Only kept IDs are deduplicated.
    unknown = sum(i not in shown for i in ids)
    dropped = {"unknown_memory": unknown} if unknown else {}
    if kept != answer.because_memory_ids or dropped != answer.dropped:
        raise ValueError("inconsistent memory citations")
    origin = of_answer(ctx, kept)
    if (origin.seed_ids, origin.exposed_seed_ids) != (
        answer.seed_ids,
        answer.exposed_seed_ids,
    ):
        raise ValueError("inconsistent citation provenance")


def read_interview(
    run: Path, questions: Path, config: ResolvedConfig, options: RunOptions
) -> list[tuple[Answer, CallRecord, str]]:
    """Return answers, matching calls and NPC slots in questionnaire order."""
    if options.pilot or "pilot" in run.resolve().parts:
        raise ValueError("pilot runs are excluded")
    if config.village.split != "test":
        raise ValueError("expected a test event")
    summary = json.loads((run / "summary.json").read_text("utf-8"))
    scenario = config.scenario
    settings = scenario.settings
    ticks = scenario.days * settings.ticks_per_day
    if summary["status"] != "finished" or summary["ticks_run"] != ticks:
        raise ValueError("expected a finished simulation")

    folder = run / "interviews" / questions.stem
    calls = _by_id(folder / "calls.jsonl", CallRecord)
    answers = _by_id(folder / "answers.jsonl", Answer)
    if calls.keys() != answers.keys():
        unmatched = sorted(calls.keys() ^ answers.keys())
        raise ValueError(f"unmatched call_id: {unmatched[0]}")

    slots = {r.character: r.slot for r in config.village.residents}
    items = load_questions(questions, config)
    expected = {
        f"interview-{phase}-{npc}-{q.id}": (phase, tick, npc, q)
        for phase, tick in (("start", 0), ("end", ticks - 1))
        for q in items
        for npc in slots
        if npc != q.about
    }
    if answers.keys() != expected.keys():
        diff = sorted(answers.keys() ^ expected.keys())
        raise ValueError(f"question coverage mismatch: {diff[0]}")

    rows = []
    for key, (phase, tick, npc, q) in expected.items():
        answer, call = answers[key], calls[key]
        ctx = InterviewContext.model_validate(call.context)
        if (
            (answer.phase, answer.npc, answer.question_id, answer.question)
            != (phase, npc, q.id, q.text)
            or (call.task, call.npc, call.tick) != ("interview", npc, tick)
            or (ctx.card.id, ctx.clock.tick, ctx.question) != (npc, tick, q.text)
            or call.model != options.tasks["speak"].model
            or call.prompt_style != settings.prompt_style
            or call.temperature != settings.temperature
        ):
            raise ValueError(f"{key}: inconsistent run or question metadata")
        # Rendering checks for stale or mixed logs. Only logged messages are exported.
        if call.messages != render("interview", ctx, call.prompt_style):
            raise ValueError(f"{key}: logged messages differ from rendered prompt")
        try:
            _check_response(answer, call, ctx)
        except ValueError as error:
            raise ValueError(f"{key}: {error}") from error
        rows.append((answer, call, slots[npc]))

    saved = json.loads((folder / "summary.json").read_text("utf-8"))
    metrics = interview_metrics(list(answers.values()))
    models = {c.served_model or c.model for c in calls.values()}
    if models != {saved["model"]} or any(saved[k] != v for k, v in metrics.items()):
        raise ValueError("interview summary differs from the logs")
    return rows

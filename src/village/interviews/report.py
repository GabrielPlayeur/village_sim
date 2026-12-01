"""What the answers look like: a few numbers, and a page to read."""

from collections import Counter
from statistics import mean
from typing import Any, get_args

from village.agents.retrieval import keywords
from village.models.content import ResolvedConfig
from village.models.interview import Answer, Phase
from village.models.provenance import bucket_of
from village.recording.common import BUCKETS, ratio


def interview_metrics(answers: list[Answer]) -> dict[str, Any]:
    """Numbers computed without any judge. They say nothing about quality."""
    return {
        "answers": len(answers),
        "fallbacks": sum(not a.valid for a in answers),
        "phases": {
            phase: _phase([a for a in answers if a.phase == phase and a.valid])
            for phase in get_args(Phase)
        },
        "change": _change(answers),
    }


def _phase(answers: list[Answer]) -> dict[str, Any]:
    origins = Counter(bucket_of(a.seed_ids, a.exposed_seed_ids) for a in answers)
    return {
        # How often an answer is said to come from something the NPC lived.
        "cites_memories_share": ratio(
            sum(bool(a.because_memory_ids) for a in answers), len(answers)
        ),
        "by_origin": {bucket: origins[bucket] for bucket in BUCKETS},
        "unknown_memories": sum(sum(a.dropped.values()) for a in answers),
        "emotions": dict(Counter(a.emotion for a in answers)),
    }


def _change(answers: list[Answer]) -> dict[str, Any]:
    """How much the words of an answer changed: 0 the same, 1 nothing in common."""
    by_question: dict[str, list[float]] = {}
    for start, end in _pairs(answers):
        if start is not None and end is not None and start.valid and end.valid:
            a, b = keywords(start.answer), keywords(end.answer)
            distance = 1 - len(a & b) / len(a | b) if a | b else 0.0
            by_question.setdefault(start.question_id, []).append(distance)
    every = [value for values in by_question.values() for value in values]
    return {
        "mean": round(mean(every), 3) if every else None,
        "by_question": {q: round(mean(v), 3) for q, v in by_question.items()},
    }


def _pairs(answers: list[Answer]) -> list[tuple[Answer | None, Answer | None]]:
    """Answers of one NPC to one question, at the start and at the end."""
    found: dict[tuple[str, str], dict[str, Answer]] = {}
    for answer in answers:
        key = (answer.question_id, answer.npc)
        found.setdefault(key, {})[answer.phase] = answer
    return [(pair.get("start"), pair.get("end")) for pair in found.values()]


def format_report(answers: list[Answer], config: ResolvedConfig, model: str) -> str:
    """Markdown: every question, with the two answers of every NPC side by side."""
    names = {card.id: card.name for card in config.characters}
    lines = [f"# Interviews: {config.scenario.name}", "", f"Model: {model}", ""]
    question_id = None
    for start, end in _pairs(answers):
        one = start or end
        assert one is not None
        if one.question_id != question_id:
            question_id = one.question_id
            lines += ["", f"## {one.question}", ""]
            lines += ["| | At the start | At the end |", "|---|---|---|"]
        lines.append(f"| {names[one.npc]} | {_cell(start)} | {_cell(end)} |")
    return "\n".join(lines) + "\n"


def _cell(answer: Answer | None) -> str:
    if answer is None:
        return ""
    text = " ".join(answer.answer.split()).replace("|", "\\|")
    sources = ", ".join(answer.because_memory_ids)
    return f"{text} *({answer.emotion}{f'; {sources}' if sources else ''})*"

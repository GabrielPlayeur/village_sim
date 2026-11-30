"""Summary of a run, computed only from its events and calls."""

from collections import Counter
from typing import Any

from village.models.activity import Trigger, primary_trigger
from village.models.records import CallRecord, Event


def build_summary(events: list[Event], calls: list[CallRecord]) -> dict[str, Any]:
    """All metrics of a run, ready for summary.json."""
    actions = [event for event in events if event.type == "action"]
    ended = [event for event in events if event.type == "conversation_ended"]
    return {
        "ticks_run": sum(event.type == "tick_started" for event in events),
        "llm_calls": dict(Counter(call.task for call in calls)),
        "decide_calls": decide_metrics(actions),
        "actions": dict(Counter(a.payload["executed"]["type"] for a in actions)),
        "illegal_actions": _reasons(actions, "illegal"),
        "conflicts": _reasons(actions, "conflict"),
        "interrupted_actions": sum(
            a.payload["outcome"] == "interrupted" for a in actions
        ),
        "invalid_outputs": invalid_outputs(calls),
        "invalid_references": invalid_references(events),
        "conversations": {
            "count": len(ended),
            "turns": sum(event.payload["turns"] for event in ended),
        },
    }


def decide_metrics(actions: list[Event]) -> dict[str, Any]:
    """Decide calls per trigger, and how many changed nothing.

    A call with several triggers counts once, under its primary trigger.
    """
    triggers = Counter(
        primary_trigger([Trigger.model_validate(t) for t in a.payload["triggers"]])
        for a in actions
    )
    continued = sum(a.payload["requested"]["type"] == "continue" for a in actions)
    interrupting = sum(a.payload["was_interrupted"] for a in actions)
    return {
        "total": len(actions),
        "by_trigger": dict(triggers),
        "continue_share": _ratio(continued, len(actions)),
        "continue_share_when_interrupted": _ratio(continued, interrupting),
    }


def invalid_outputs(calls: list[CallRecord]) -> dict[str, dict[str, int]]:
    """Failed attempts by task and error type, and calls that ended in a fallback."""
    result: dict[str, Counter] = {}
    for call in calls:
        counter = result.setdefault(call.task, Counter())
        counter.update(call.errors)
        counter["fallbacks"] += not call.valid
    return {task: dict(counter) for task, counter in result.items()}


def invalid_references(events: list[Event]) -> dict[str, dict[str, int]]:
    """Valid outputs that pointed at things that do not exist, by task and reason."""
    tasks = {"action": "decide", "reflect": "reflect"}
    result: dict[str, Counter[str]] = {}
    for event in events:
        if event.type in tasks:
            counter = result.setdefault(tasks[event.type], Counter())
            counter.update(event.payload["dropped"])
    return {task: dict(counter) for task, counter in result.items()}


def _reasons(actions: list[Event], outcome: str) -> dict[str, int]:
    matching = [a for a in actions if a.payload["outcome"] == outcome]
    return dict(Counter(a.payload["reason"] for a in matching))


def _ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None

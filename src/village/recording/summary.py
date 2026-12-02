"""Summary of a run, computed only from its events and calls."""

from collections import Counter
from typing import Any

from village.models.activity import Trigger, primary_trigger
from village.models.records import CallRecord, Event
from village.recording.behaviour import npc_metrics, task_metrics, whisper_metrics
from village.recording.common import ratio
from village.recording.gatherings import gathering_metrics
from village.recording.metrics import (
    affinity_metrics,
    fact_metrics,
    intention_metrics,
    plan_metrics,
)


def build_summary(events: list[Event], calls: list[CallRecord]) -> dict[str, Any]:
    """All metrics of a run, ready for summary.json."""
    actions = [event for event in events if event.type == "action"]
    ended = [event for event in events if event.type == "conversation_ended"]
    return {
        "status": _status(events),
        "models": _models(calls),
        "ticks_run": sum(event.type == "tick_started" for event in events),
        "llm_calls": dict(Counter(call.task for call in calls)),
        "token_usage": usage_metrics(calls),
        "decide_calls": decide_metrics(events),
        "actions": dict(
            Counter(
                (a.payload["executed"] or {"type": "none"})["type"] for a in actions
            )
        ),
        "illegal_actions": _reasons(actions, "illegal"),
        "conflicts": _reasons(actions, "conflict"),
        "interrupted_actions": sum(
            a.payload["outcome"] == "interrupted" for a in actions
        ),
        "fallback_actions": sum(a.payload["outcome"] == "fallback" for a in actions),
        "invalid_outputs": invalid_outputs(calls),
        "invalid_references": invalid_references(events),
        "conversations": {
            "count": len(ended),
            "turns": sum(event.payload["turns"] for event in ended),
        },
        "intentions": intention_metrics(events),
        "plans": plan_metrics(events),
        "affinity": affinity_metrics(events),
        "facts": fact_metrics(events),
        "whispers": whisper_metrics(events),
        "gatherings": gathering_metrics(events),
        "tasks": task_metrics(events),
        "npcs": npc_metrics(events),
    }


def usage_metrics(calls: list[CallRecord]) -> dict[str, dict[str, Any]]:
    """Mean tokens per call and task, as the backend reported them.

    cached is None when the backend never said (vLLM needs
    --enable-prompt-tokens-details). Calls with thinking should be 0.
    """
    result = {}
    for task in sorted({call.task for call in calls}):
        mine = [call for call in calls if call.task == task]
        known = [call for call in mine if call.prompt_tokens is not None]
        cached = [call for call in known if call.cached_tokens is not None]
        prompt = sum(call.prompt_tokens or 0 for call in known)
        hits = sum(call.cached_tokens or 0 for call in cached)
        result[task] = {
            "calls_with_usage": len(known),
            "mean_prompt": ratio(prompt, len(known)),
            "mean_cached": ratio(hits, len(cached)) if cached else None,
            "cached_share": ratio(hits, sum(c.prompt_tokens or 0 for c in cached))
            if cached
            else None,
            "mean_completion": ratio(
                sum(call.completion_tokens or 0 for call in known), len(known)
            ),
            "calls_with_thinking": sum(call.thinking for call in mine),
        }
    return result


def decide_metrics(events: list[Event]) -> dict[str, Any]:
    """Decide calls per trigger, and how many changed nothing.

    A call with several triggers counts once, under its primary trigger.
    """
    # An action agreed in a conversation was not a decide call, whatever its outcome.
    actions = [
        event
        for event in events
        if event.type == "action" and not event.payload.get("agreed_in")
    ]
    triggers = Counter(
        primary_trigger([Trigger.model_validate(t) for t in a.payload["triggers"]])
        for a in actions
    )
    continued = sum(a.payload["requested"]["type"] == "continue" for a in actions)
    interrupting = sum(a.payload["was_interrupted"] for a in actions)
    return {
        "total": len(actions),
        "if_every_tick": sum(
            len(event.actors)
            for event in events
            if event.type == "tick_started" and event.payload["time_of_day"] != "night"
        ),
        "by_trigger": dict(triggers),
        "continue_share": ratio(continued, len(actions)),
        "continue_share_when_interrupted": ratio(continued, interrupting),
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
    tasks = {"action": "decide", "utterance": "speak", "reflect": "reflect"}
    result: dict[str, Counter[str]] = {}
    for event in events:
        if event.type in tasks:
            counter = result.setdefault(tasks[event.type], Counter())
            counter.update(event.payload["dropped"])
    return {task: dict(counter) for task, counter in result.items()}


def _status(events: list[Event]) -> str:
    """Is the run finished, stopped (by its budget or backend) or crashed?"""
    last = events[-1].type if events else None
    return {"run_ended": "finished", "run_stopped": "stopped"}.get(last, "crashed")


def _models(calls: list[CallRecord]) -> dict[str, list[str]]:
    """The exact models that answered each task."""
    result: dict[str, set[str]] = {}
    for call in calls:
        name = call.served_model or call.model
        result.setdefault(call.task, set()).add(name)
    return {task: sorted(names) for task, names in result.items()}


def _reasons(actions: list[Event], outcome: str) -> dict[str, int]:
    matching = [a for a in actions if a.payload["outcome"] == outcome]
    return dict(Counter(a.payload["reason"] for a in matching))

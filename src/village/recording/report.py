"""A short readable version of the summary, printed at the end of a run."""

from typing import Any


def format_summary(summary: dict[str, Any]) -> str:
    """A few lines for the terminal. summary.json has everything."""
    calls, decide = summary["llm_calls"], summary["decide_calls"]
    intentions = summary["intentions"]
    gatherings, tasks = summary["gatherings"], summary["tasks"]
    whispers = summary["whispers"]
    lines = [
        f"Ticks run:       {summary['ticks_run']}",
        f"LLM calls:       {_counts(calls)}",
        *_usage(summary["token_usage"]),
        f"Decide calls:    {decide['total']} instead of {decide['if_every_tick']} "
        f"({_counts(decide['by_trigger'])})",
        f"Continue share:  {decide['continue_share']} "
        f"({decide['continue_share_when_interrupted']} when interrupted)",
        f"Illegal actions: {_counts(summary['illegal_actions'])}",
        f"Conflicts:       {_counts(summary['conflicts'])}",
        f"Conversations:   {summary['conversations']['count']}",
        f"Intentions:      {_counts(intentions['by_origin'])}; acted on "
        f"{intentions['acted_on_share']}",
        f"Gatherings:      {_counts(gatherings['by_origin'])} "
        f"(out of {gatherings['co_presence_episodes']} times 3+ people stayed together)",
        f"Tasks:           {_counts(tasks['by_kind'])}; entropy "
        f"{tasks['kind_entropy']}, {tasks['mean_distinct_per_npc']} distinct per NPC, "
        f"work share {tasks['work_share']}",
        f"Whispers:        {whispers['count']} ({whispers['fact_share']} with a fact, "
        f"{whispers['mean_observers']} observers on average)",
        f"Plan adherence:  {summary['plans']['adherence']}",
        f"Affinity change: "
        f"{summary['affinity']['mean_absolute_change_per_day']} per day and pair",
    ]
    for seed_id, fact in summary["facts"].items():
        path = ", ".join(
            f"{step['npc']} (tick {step['tick']}, {step['via']} by {step['from']})"
            for step in fact["spread"]
        )
        lines.append(f"{seed_id}: reached {fact['reached']}: {path}")
    for task, errors in summary["invalid_outputs"].items():
        bad = {reason: n for reason, n in errors.items() if n}
        if bad:
            lines.append(f"Invalid {task} outputs: {_counts(bad)}")
    return "\n".join(lines)


def _counts(counts: dict[str, int]) -> str:
    return ", ".join(f"{n} {name}" for name, n in counts.items()) or "none"


def _usage(usage: dict[str, dict[str, Any]]) -> list[str]:
    """Mean tokens per call, when the backend reported them."""
    lines = []
    for task, u in usage.items():
        if not u["calls_with_usage"]:
            continue
        cached = "" if u["cached_share"] is None else f" ({u['cached_share']} cached)"
        thinking = (
            f", {u['calls_with_thinking']} WITH THINKING"
            if u["calls_with_thinking"]
            else ""
        )
        lines.append(
            f"  {task + ':':9s}      {u['mean_prompt']} in{cached}, "
            f"{u['mean_completion']} out per call{thinking}"
        )
    return lines

"""The metrics table of the overview page."""

import html
from typing import Any


def metrics_section(s: dict[str, Any]) -> str:
    """A few lines of summary.json."""
    decide, intentions = s["decide_calls"], s["intentions"]
    rows: list[tuple[str, Any, str]] = [
        ("Ticks run", s["ticks_run"], "24 per day"),
        ("LLM calls", _counts(s["llm_calls"]), "by task"),
        ("Decide calls", decide["total"], f"{decide['if_every_tick']} if every tick"),
        ("Decide triggers", _counts(decide["by_trigger"]), "primary trigger"),
        ("Illegal actions", _counts(s["illegal_actions"]), "the model's fault"),
        ("Conflicts", _counts(s["conflicts"]), "someone acted first"),
        ("Conversations", s["conversations"]["count"], "up to max_turns lines"),
        (
            "Whispers",
            s["whispers"]["count"],
            f"{s['whispers']['share_of_lines']} of all lines",
        ),
        ("Intentions", _counts(intentions["by_origin"]), "provenance buckets"),
        ("Plan adherence", s["plans"]["adherence"], "share of slots followed"),
        (
            "Affinity change",
            s["affinity"]["mean_absolute_change_per_day"],
            "per day and directed pair",
        ),
        ("Gatherings", _counts(s["gatherings"]["by_origin"]), "detected in the log"),
    ]
    rows += [
        (f"Reach of {name}", rumor["reached"], _counts(rumor["by_via"]))
        for name, rumor in s["rumors"].items()
    ]
    body = "".join(
        f"<tr><td>{a}</td><td>{html.escape(str(b))}</td><td>{html.escape(c)}</td></tr>"
        for a, b, c in rows
    )
    return (
        '<section id="example-metrics"><h2>Example: metrics of the run</h2><table>'
        "<thead><tr><th>Metric</th><th>Value</th><th>Note</th></tr></thead>"
        f"<tbody>{body}</tbody></table></section>"
    )


def _counts(counts: dict[str, int]) -> str:
    return ", ".join(f"{n} {name}" for name, n in counts.items() if n) or "none"

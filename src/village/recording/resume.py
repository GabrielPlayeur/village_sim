"""Get the logs of an interrupted run ready to be replayed.

Resuming starts again from tick 0 and answers from calls.jsonl as long as it can. The
engine is deterministic, so this rebuilds the exact state of the run without paying for
any logged call again, and without having to save and restore that state.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from village.models.records import CallRecord, Event


@dataclass
class KnownLogs:
    """What was already logged. Empty for a new run."""

    events: list[str] = field(default_factory=list)  # raw lines
    calls: list[CallRecord] = field(default_factory=list)


def recover_logs(run_dir: Path) -> KnownLogs:
    """Read both logs, removing what the interruption spoiled."""
    calls = [
        CallRecord.model_validate_json(line)
        for line in _complete_lines(run_dir / "calls.jsonl")
    ]
    # Fallbacks written while the backend was dying are asked again.
    healthy = len(calls)
    while healthy and _is_dead(calls[healthy - 1]):
        healthy -= 1
    lines = _complete_lines(run_dir / "events.jsonl")
    if healthy < len(calls):
        # What followed the first of them will be different this time.
        first = min(call.tick for call in calls[healthy:])
        lines = [x for x in lines if Event.model_validate_json(x).tick < first]
    lines = [x for x in lines if Event.model_validate_json(x).type != "run_stopped"]
    known = KnownLogs(lines, calls[:healthy])
    _rewrite(run_dir / "events.jsonl", known.events)
    _rewrite(run_dir / "calls.jsonl", [c.model_dump_json() for c in known.calls])
    return known


def _is_dead(call: CallRecord) -> bool:
    return not call.valid and set(call.errors) == {"backend_error"}


def _complete_lines(path: Path) -> list[str]:
    """Lines of a file. A last line without its end was cut by the crash."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    return text[: text.rfind("\n") + 1].splitlines() if "\n" in text else []


def _rewrite(path: Path, lines: list[str]) -> None:
    """Replace a file in one step, so that a crash here loses nothing."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    os.replace(temporary, path)

"""Read run folders: which runs there are, and what each one is. No Pygame here."""

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

FOLDER_DATE = re.compile(r"^\d{4}(\d{2})(\d{2})-(\d{2})(\d{2})")


@dataclass(frozen=True)
class RunInfo:
    path: Path
    scenario: str
    model: str = "?"
    date: str = ""
    situation: str = ""
    days: int | None = None
    seed: int | None = None
    villagers: list[tuple[str, str]] = field(default_factory=list)  # name, role
    status: str = "unfinished"
    ticks_run: int | None = None
    calls: dict[str, int] = field(default_factory=dict)


def read_json(path: Path) -> dict:
    """The object in a JSON file, or {} if it is missing or broken."""
    try:
        content = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return content if isinstance(content, dict) else {}


def read_events(path: Path) -> Iterator[dict]:
    """The events of a run. A last line still being written is left out."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                yield json.loads(line)
            except ValueError:
                if line.endswith("\n"):
                    raise


def read_run(folder: Path) -> RunInfo:
    config = read_json(folder / "config.json")
    summary = read_json(folder / "summary.json")
    tasks = read_json(folder / "run.json").get("tasks", {})
    scenario = config.get("scenario", {})
    models = {task.get("model", "").split("/")[-1] for task in tasks.values()} - {""}
    date = FOLDER_DATE.match(folder.name)
    return RunInfo(
        path=folder,
        scenario=scenario.get("name") or folder.name,
        model=", ".join(sorted(models)) or "?",
        date=f"{date[2]}/{date[1]} {date[3]}:{date[4]}" if date else "",
        situation=scenario.get("situation") or "",
        days=scenario.get("days"),
        seed=scenario.get("seed"),
        villagers=[
            (c.get("name") or c.get("id", "?"), c.get("role", "?"))
            for c in config.get("characters", [])
        ],
        status=summary.get("status") or "unfinished",
        ticks_run=summary.get("ticks_run"),
        calls=summary.get("llm_calls", {}),
    )


def is_pilot(folder: Path) -> bool:
    """A trial run (--pilot): made with other models than the server's, never shown."""
    flagged = read_json(folder / "run.json").get("pilot") is True
    return flagged or "pilot" in folder.parts


def find_runs(roots: Iterable[Path]) -> list[RunInfo]:
    """Every run under the roots but the pilots, newest first (by folder date)."""
    folders = {
        events.parent
        for root in roots
        if Path(root).is_dir()
        for events in Path(root).rglob("events.jsonl")
    }
    folders = {folder for folder in folders if not is_pilot(folder)}
    newest = sorted(folders, key=lambda f: (f.name, str(f)), reverse=True)
    return [read_run(folder) for folder in newest]

"""events.jsonl and world snapshots."""

from pathlib import Path
from typing import Any

from village.errors import ReplayMismatch
from village.models.records import Event, EventType, NpcSnapshot, Snapshot
from village.models.social import AffinitySnapshot
from village.world.state import WorldState


class EventLog:
    """Writes events as they happen and keeps them in memory for the summary.

    A resumed run passes the lines it already wrote: they must happen again in the same
    way, and are not written twice.
    """

    def __init__(self, run_dir: Path, known: list[str] | None = None) -> None:
        self._file = (run_dir / "events.jsonl").open("a", encoding="utf-8")
        self._known = known or []
        self.events: list[Event] = []

    def emit(
        self, tick: int, type: EventType, actors: list[str], **payload: Any
    ) -> Event:
        """Append one event."""
        event = Event(
            seq=len(self.events), tick=tick, type=type, actors=actors, payload=payload
        )
        self.events.append(event)
        line = event.model_dump_json()
        if event.seq >= len(self._known):
            self._file.write(line + "\n")
            self._file.flush()
        elif line != self._known[event.seq]:
            raise ReplayMismatch(
                f"event {event.seq} ({type}) is not the same as before"
            )
        return event

    def close(self) -> None:
        """Close the file."""
        self._file.close()


def write_snapshot(run_dir: Path, state: WorldState, name: str | None = None) -> None:
    """Save the full world state, for the viewer and the interviews."""
    tick, clock = state.tick, state.clock
    snapshot = Snapshot(
        tick=tick,
        day=clock.day(tick),
        time_of_day=clock.time_of_day(tick),
        npcs={
            npc.id: NpcSnapshot(
                location=npc.location,
                activity=npc.activity,
                memories=npc.memories.entries,
                opinions=npc.opinions,
                intentions=npc.intentions,
                plan=npc.plan,
            )
            for npc in state.npcs.values()
        },
    )
    path = run_dir / "snapshots" / f"{name or f'tick_{tick:05d}'}.json"
    path.write_text(snapshot.model_dump_json(indent=2), encoding="utf-8")


def write_affinity(run_dir: Path, state: WorldState, day: int) -> None:
    """Save who likes whom, as one step of the social graph over time."""
    npcs = state.npcs.values()
    snapshot = AffinitySnapshot(
        day=day,
        affinity={
            npc.id: {other: o.affinity for other, o in npc.opinions.items()}
            for npc in npcs
        },
        notes={
            npc.id: {other: o.note for other, o in npc.opinions.items()} for npc in npcs
        },
    )
    path = run_dir / "snapshots" / f"affinity_day_{day:02d}.json"
    path.write_text(snapshot.model_dump_json(indent=2), encoding="utf-8")

"""events.jsonl and world snapshots."""

from pathlib import Path
from typing import Any

from village.models.records import Event, EventType, NpcSnapshot, Snapshot
from village.models.social import AffinitySnapshot
from village.world.state import WorldState


class EventLog:
    """Writes events as they happen and keeps them in memory for the summary."""

    def __init__(self, run_dir: Path) -> None:
        self._path = run_dir / "events.jsonl"
        self._file = self._path.open("w", encoding="utf-8")
        self.events: list[Event] = []

    def emit(
        self, tick: int, type: EventType, actors: list[str], **payload: Any
    ) -> Event:
        """Append one event."""
        event = Event(
            seq=len(self.events), tick=tick, type=type, actors=actors, payload=payload
        )
        self.events.append(event)
        self._file.write(event.model_dump_json() + "\n")
        self._file.flush()
        return event

    def close(self) -> None:
        """Close the file."""
        self._file.close()


def write_snapshot(run_dir: Path, state: WorldState) -> None:
    """Save the full world state, so the viewer can jump without replaying."""
    tick, clock = state.tick, state.clock
    snapshot = Snapshot(
        tick=tick,
        day=clock.day(tick),
        time_of_day=clock.time_of_day(tick),
        npcs={
            npc.id: NpcSnapshot(
                location=npc.location,
                inventory=npc.inventory,
                activity=npc.activity,
                memories=npc.memories.entries,
                opinions=npc.opinions,
                intentions=npc.intentions,
                plan=npc.plan,
            )
            for npc in state.npcs.values()
        },
        gatherings=list(state.gatherings.values()),
        location_items=state.location_items,
    )
    path = run_dir / "snapshots" / f"tick_{tick:05d}.json"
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

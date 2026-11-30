"""Everything that enters an NPC's memory goes through here."""

from village.models.activity import Trigger
from village.models.memory import MemoryEntry, MemoryKind
from village.sim.simulation import Simulation
from village.world.state import NpcState


def remember(
    sim: Simulation,
    npc: NpcState,
    kind: MemoryKind,
    content: str,
    source: str,
    importance: int | None = None,
) -> MemoryEntry:
    """Store a memory, log it, and queue a decision if it is important enough."""
    entry = npc.memories.add(sim.tick, kind, content, source, importance)
    sim.events.emit(sim.tick, "memory_added", [npc.id], memory=entry.model_dump())
    if entry.importance >= sim.settings.interrupt_importance:
        npc.pending_triggers.append(
            Trigger(type="important_memory", detail=content, memory_id=entry.id)
        )
    return entry


def witness(
    sim: Simulation, location: str, text: str, source: str, exclude: tuple[str, ...]
) -> None:
    """Everyone awake at a location remembers what they saw."""
    for npc in sim.state.at(location, exclude):
        if not npc.is_asleep:
            remember(sim, npc, "observation", text, source)

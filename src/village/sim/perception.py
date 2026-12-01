"""Everything that enters an NPC's memory goes through here."""

from typing import Any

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
    **links: Any,
) -> MemoryEntry:
    """Store a memory, log it, and queue a decision if it is new and important enough.

    `links` are the optional seed_ids and rumor_id of the memory.
    """
    entry, is_new = npc.memories.add(
        sim.tick, kind, content, source, importance, **links
    )
    if is_new and sim.embedding is not None:
        sim.embedding.index(content)
    event = "memory_added" if is_new else "memory_refreshed"
    sim.events.emit(sim.tick, event, [npc.id], memory=entry.model_dump())
    if is_new and entry.importance >= sim.settings.interrupt_importance:
        npc.pending_triggers.append(
            Trigger(type="important_memory", detail=content, memory_id=entry.id)
        )
    return entry


def witness(
    sim: Simulation,
    location: str,
    text: str,
    source: str,
    exclude: tuple[str, ...] = (),
    importance: int | None = None,
    **links: Any,
) -> list[str]:
    """Everyone awake at a location remembers what they saw. Returns their ids."""
    witnesses = [npc for npc in sim.state.at(location, exclude) if not npc.is_asleep]
    for npc in witnesses:
        remember(sim, npc, "observation", text, source, importance, **links)
    return [npc.id for npc in witnesses]

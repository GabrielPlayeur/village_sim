"""Everything that enters an NPC's memory goes through here."""

from typing import Any

from village.agents.provenance import still_mentioned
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

    `links` are the optional seed_ids of the memory: only those whose fact the content
    still speaks of are kept.
    """
    if links.get("seed_ids"):
        links["seed_ids"] = still_mentioned(links["seed_ids"], content, sim.facts)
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


def see_each_other(sim: Simulation) -> None:
    """At the end of a waking hour, everyone awake notes who is with them. Absent
    people are then shown with where they were last seen, so that nobody has to search
    the whole village for them."""
    for npc in sim.state.npcs.values():
        if npc.is_asleep:
            continue
        for other in sim.state.at(npc.location, (npc.id,)):
            npc.last_seen[other.id] = (npc.location, sim.tick, False)


def witness(
    sim: Simulation,
    location: str,
    text: str,
    source: str,
    exclude: tuple[str, ...] = (),
    importance: int | None = None,
    kind: MemoryKind = "observation",
    **links: Any,
) -> list[str]:
    """Everyone awake at a location remembers what they saw. Returns their ids."""
    witnesses = [npc for npc in sim.state.at(location, exclude) if not npc.is_asleep]
    for npc in witnesses:
        remember(sim, npc, kind, text, source, importance, **links)
    return [npc.id for npc in witnesses]

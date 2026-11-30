"""Build prompt contexts: what one NPC can perceive and remember right now."""

from village.agents.retrieval import retrieve
from village.models.activity import Trigger
from village.models.content import SimSettings
from village.models.contexts import (
    ClockView,
    DecideContext,
    Line,
    Named,
    PersonView,
    SpeakContext,
)
from village.models.memory import MemoryEntry
from village.world.actions import legal_actions
from village.world.clock import Clock
from village.world.graph import LocationGraph
from village.world.state import NpcState, WorldState


def decide_context(
    state: WorldState,
    graph: LocationGraph,
    clock: Clock,
    settings: SimSettings,
    npc: NpcState,
    triggers: list[Trigger],
    tick: int,
) -> DecideContext:
    """Everything an NPC knows when it must choose an action."""
    present = [_person(npc, other) for other in state.at(npc.location, (npc.id,))]
    query = " ".join(
        [state.location_name(npc.location)]
        + [person.name for person in present]
        + [trigger.detail for trigger in triggers]
    )
    here = next(loc for loc in state.world.locations if loc.id == npc.location)
    return DecideContext(
        clock=_clock_view(clock, tick),
        card=npc.card,
        location=_location(state, npc.location),
        location_description=here.description,
        neighbors=[_location(state, loc) for loc in graph.neighbors(npc.location)],
        workplace=_location(state, npc.card.workplace),
        present=present,
        inventory=[_item(state, item) for item in npc.inventory],
        items_here=[_item(state, item) for item in state.location_items[npc.location]],
        memories=_memories(npc, query, tick, settings),
        activity=npc.activity,
        activity_remaining=npc.activity.remaining(tick) if npc.activity else 0,
        triggers=triggers,
        legal_actions=legal_actions(state, graph, npc),
    )


def speak_context(
    state: WorldState,
    clock: Clock,
    settings: SimSettings,
    npc: NpcState,
    partner: NpcState,
    transcript: list[Line],
    turns_left: int,
    tick: int,
) -> SpeakContext:
    """Everything an NPC knows when it must say one line."""
    last_line = transcript[-1].text if transcript else ""
    query = f"{partner.name} {last_line}"
    # The transcript already shows this conversation's lines: do not repeat them.
    earlier = [
        m
        for m in npc.memories.entries
        if m.tick < tick or m.kind not in ("heard", "conversation")
    ]
    return SpeakContext(
        clock=_clock_view(clock, tick),
        card=npc.card,
        location=_location(state, npc.location),
        partner=_person(npc, partner),
        transcript=list(transcript),
        turns_left=turns_left,
        memories=_memories(npc, query, tick, settings, earlier),
    )


def _memories(
    npc: NpcState,
    query: str,
    tick: int,
    settings: SimSettings,
    entries: list[MemoryEntry] | None = None,
) -> list[MemoryEntry]:
    """Best memories, in chronological order because prompts read better that way."""
    pool = npc.memories.entries if entries is None else entries
    best = retrieve(pool, query, tick, settings.retrieval)
    order = {memory.id: index for index, memory in enumerate(pool)}
    return sorted(best, key=lambda memory: order[memory.id])


def _clock_view(clock: Clock, tick: int) -> ClockView:
    return ClockView(
        tick=tick, day=clock.day(tick), time_of_day=clock.time_of_day(tick)
    )


def _location(state: WorldState, location: str) -> Named:
    return Named(id=location, name=state.location_name(location))


def _item(state: WorldState, item: str) -> Named:
    return Named(id=item, name=state.item_name(item))


def _person(npc: NpcState, other: NpcState) -> PersonView:
    opinion = npc.opinions[other.id]
    return PersonView(
        id=other.id,
        name=other.name,
        role=other.card.role,
        affinity=opinion.affinity,
        note=opinion.note,
    )

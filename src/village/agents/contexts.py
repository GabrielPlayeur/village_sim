"""Build prompt contexts: what one NPC can perceive and remember right now."""

from village.agents.retrieval import retrieve
from village.models.activity import Trigger
from village.models.content import SimSettings
from village.models.contexts import (
    ClockView,
    DecideContext,
    GatheringView,
    Line,
    Named,
    NextStep,
    PersonView,
    ReflectContext,
    RumorView,
    SpeakContext,
)
from village.models.memory import MemoryEntry
from village.models.social import Gathering
from village.world.actions import legal_actions
from village.world.state import NpcState, WorldState


def decide_context(
    state: WorldState, settings: SimSettings, npc: NpcState, triggers: list[Trigger]
) -> DecideContext:
    """Everything an NPC knows when it must choose an action."""
    present = [_person(npc, other) for other in state.at(npc.location, (npc.id,))]
    query = " ".join(
        [state.location_name(npc.location)]
        + [person.name for person in present]
        + [trigger.detail for trigger in triggers]
    )
    here = next(loc for loc in state.world.locations if loc.id == npc.location)
    neighbors = state.graph.neighbors(npc.location)
    return DecideContext(
        clock=_clock_view(state),
        card=npc.card,
        location=_location(state, npc.location),
        location_description=here.description,
        neighbors=[_location(state, loc) for loc in neighbors],
        workplace=_location(state, npc.card.workplace),
        places=[_location(state, loc.id) for loc in state.world.locations],
        present=present,
        inventory=[_item(state, item) for item in npc.inventory],
        items_here=[_item(state, item) for item in state.location_items[npc.location]],
        memories=_memories(state, settings, npc, query, npc.memories.entries),
        activity=npc.activity,
        activity_remaining=npc.activity.remaining(state.tick) if npc.activity else 0,
        triggers=triggers,
        intentions=npc.active_intentions,
        plan_slot=npc.plan_slot(state.tick),
        gatherings=_gatherings(state, npc),
        next_steps=_next_steps(state, npc),
        legal_actions=legal_actions(state, npc),
    )


def speak_context(
    state: WorldState,
    settings: SimSettings,
    npc: NpcState,
    partner: NpcState,
    transcript: list[Line],
    turns_left: int,
    confrontation_topic: str | None,
) -> SpeakContext:
    """Everything an NPC knows when it must say one line."""
    last_line = transcript[-1].text if transcript else ""
    query = f"{partner.name} {confrontation_topic or ''} {last_line}"
    # The transcript already shows this conversation's lines: do not repeat them.
    earlier = [
        m
        for m in npc.memories.entries
        if m.tick < state.tick or m.kind not in ("heard", "rumor", "conversation")
    ]
    return SpeakContext(
        clock=_clock_view(state),
        card=npc.card,
        location=_location(state, npc.location),
        partner=_person(npc, partner),
        transcript=list(transcript),
        turns_left=turns_left,
        is_confrontation=confrontation_topic is not None,
        topic=confrontation_topic,
        memories=_memories(state, settings, npc, query, earlier),
        intentions=npc.active_intentions,
        rumors=[
            RumorView(
                id=version.rumor_id,
                text=version.text,
                seed_id=state.rumors.rumors[version.rumor_id].seed_id,
            )
            for version in state.rumors.known_by(npc.id)
        ],
        gatherings=_gatherings(state, npc),
    )


def reflect_context(
    state: WorldState, settings: SimSettings, npc: NpcState
) -> ReflectContext:
    """Everything an NPC knows when it looks back on its day."""
    new = npc.memories.entries[npc.reflected_count :]
    # Keep the most important ones (newest first on ties), then restore the order.
    ranked = sorted(new, key=lambda m: (m.importance, m.tick), reverse=True)
    kept = {memory.id for memory in ranked[: settings.reflect_memory_limit]}
    return ReflectContext(
        clock=_clock_view(state),
        card=npc.card,
        memories=[memory for memory in new if memory.id in kept],
        people=[_person(npc, o) for o in state.npcs.values() if o.id != npc.id],
        intentions=npc.active_intentions,
        gatherings=_gatherings(state, npc),
        locations=[_location(state, loc.id) for loc in state.world.locations],
    )


def _next_steps(state: WorldState, npc: NpcState) -> list[NextStep]:
    """Moves are one edge at a time: point the way instead of testing pathfinding."""
    slot = npc.plan_slot(state.tick)
    goals = [slot.location] if slot else []
    goals += [gathering.location for gathering in state.known_gatherings(npc.id)]
    steps = []
    for goal in dict.fromkeys(goals):
        step = state.graph.next_step(npc.location, goal)
        if step is not None:
            steps.append(
                NextStep(goal=_location(state, goal), step=_location(state, step))
            )
    return steps


def _memories(
    state: WorldState,
    settings: SimSettings,
    npc: NpcState,
    query: str,
    pool: list[MemoryEntry],
) -> list[MemoryEntry]:
    """Best memories, in chronological order because prompts read better that way."""
    best = {m.id for m in retrieve(pool, query, state.tick, settings.retrieval)}
    return [memory for memory in pool if memory.id in best]


def _gatherings(state: WorldState, npc: NpcState) -> list[GatheringView]:
    return [_gathering(state, g) for g in state.known_gatherings(npc.id)]


def _gathering(state: WorldState, gathering: Gathering) -> GatheringView:
    host = state.npcs[gathering.host]
    return GatheringView(
        id=gathering.id,
        host=Named(id=host.id, name=host.name),
        purpose=gathering.purpose,
        location=_location(state, gathering.location),
        day=gathering.day,
        time_of_day=gathering.time_of_day,
        seed_ids=gathering.seed_ids,
    )


def _clock_view(state: WorldState) -> ClockView:
    return ClockView(
        tick=state.tick,
        day=state.clock.day(state.tick),
        time_of_day=state.clock.time_of_day(state.tick),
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

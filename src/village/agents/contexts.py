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
    ReflectContext,
    RumorView,
    SpeakContext,
)
from village.models.memory import MemoryEntry
from village.world.actions import legal_actions
from village.world.state import NpcState, WorldState

_SPOKEN = ("heard", "whispered", "rumor", "conversation")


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
    workplace = npc.role.workplace
    return DecideContext(
        clock=_clock_view(state),
        card=npc.card,
        role=npc.role,
        location=_location(state, npc.location),
        location_description=here.description,
        neighbors=[_location(state, loc) for loc in neighbors],
        workplace=workplace and _location(state, workplace),
        home=_location(state, npc.home),
        center=_location(state, state.world.center),
        places=[_location(state, loc.id) for loc in state.world.locations],
        present=present,
        absent=_known_people(state, npc, [npc.id, *[p.id for p in present]]),
        memories=_memories(state, settings, npc, query, npc.memories.entries),
        activity=npc.activity,
        activity_remaining=npc.activity.remaining(state.tick) if npc.activity else 0,
        triggers=triggers,
        intentions=npc.active_intentions,
        plan_slot=npc.plan_slot(state.tick),
        legal_actions=legal_actions(state, npc),
    )


def speak_context(
    state: WorldState,
    settings: SimSettings,
    npc: NpcState,
    partner: NpcState,
    transcript: list[Line],
    turns_left: int,
    topic: str | None,
) -> SpeakContext:
    """Everything an NPC knows when it must say one line."""
    last_line = transcript[-1].text if transcript else ""
    query = f"{partner.name} {topic or ''} {last_line}"
    # The transcript already shows this conversation's lines: do not repeat them.
    earlier = [
        m for m in npc.memories.entries if m.tick < state.tick or m.kind not in _SPOKEN
    ]
    return SpeakContext(
        clock=_clock_view(state),
        card=npc.card,
        role=npc.role,
        location=_location(state, npc.location),
        partner=_person(npc, partner),
        bystanders=[
            Named(id=o.id, name=o.name)
            for o in state.at(npc.location, (npc.id, partner.id))
        ],
        others=_known_people(state, npc, [npc.id, partner.id]),
        transcript=list(transcript),
        turns_left=turns_left,
        topic=topic,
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
    )


def reflect_context(
    state: WorldState, settings: SimSettings, npc: NpcState
) -> ReflectContext:
    """Everything an NPC knows when it looks back on its day."""
    new = [m for m in npc.memories.entries if m.tick > npc.last_reflection]
    # Keep the most important ones (newest first on ties), then restore the order.
    ranked = sorted(new, key=lambda m: (m.importance, m.tick), reverse=True)
    kept = {memory.id for memory in ranked[: settings.reflect_memory_limit]}
    return ReflectContext(
        clock=_clock_view(state),
        card=npc.card,
        role=npc.role,
        memories=[memory for memory in new if memory.id in kept],
        people=[_person(npc, o) for o in state.npcs.values() if o.id != npc.id],
        intentions=npc.active_intentions,
        locations=[_location(state, loc.id) for loc in state.world.locations],
    )


def _memories(
    state: WorldState,
    settings: SimSettings,
    npc: NpcState,
    query: str,
    pool: list[MemoryEntry],
) -> list[MemoryEntry]:
    """Best memories, in chronological order because prompts read better that way."""
    ranked = retrieve(pool, query, state.tick, settings.retrieval, state.relevance)
    best = {memory.id for memory in ranked}
    return [memory for memory in pool if memory.id in best]


def _clock_view(state: WorldState) -> ClockView:
    return ClockView(
        tick=state.tick,
        day=state.clock.day(state.tick),
        time_of_day=state.clock.time_of_day(state.tick),
    )


def _location(state: WorldState, location: str) -> Named:
    return Named(id=location, name=state.location_name(location))


def _person(npc: NpcState, other: NpcState) -> PersonView:
    opinion = npc.opinions[other.id]
    return PersonView(
        id=other.id,
        name=other.name,
        role=other.role.name,
        affinity=opinion.affinity,
        note=opinion.note,
    )


def _known_people(
    state: WorldState, npc: NpcState, exclude: list[str]
) -> list[PersonView]:
    """Opinions are always in the prompt, except those that say nothing."""
    people = [_person(npc, o) for o in state.npcs.values() if o.id not in exclude]
    return [person for person in people if person.affinity != 0]

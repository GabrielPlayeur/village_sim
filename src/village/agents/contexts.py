"""Build prompt contexts: what one NPC can perceive and remember right now."""

from village.agents.retrieval import retrieve
from village.models.activity import Trigger
from village.models.content import SimSettings
from village.models.contexts import (
    ClockView,
    DecideContext,
    InterviewContext,
    Line,
    Named,
    PersonView,
    ReflectContext,
    SaidLine,
    SpeakContext,
    SummarizeContext,
)
from village.models.memory import MemoryEntry
from village.world.actions import legal_actions
from village.world.state import NpcState, WorldState

INTERVIEW_MEMORIES = 15
_SPOKEN = ("heard", "whispered", "conversation")


def decide_context(
    state: WorldState, settings: SimSettings, npc: NpcState, triggers: list[Trigger]
) -> DecideContext:
    """Everything an NPC knows when it must choose an action."""
    present = [
        _person(npc, other, doing=_doing(state, other))
        for other in state.at(npc.location, (npc.id,))
    ]
    query = " ".join(
        [state.location_name(npc.location)]
        + [person.name for person in present]
        + [trigger.detail for trigger in triggers]
    )
    here = next(loc for loc in state.world.locations if loc.id == npc.location)
    # Every other place: go_to walks there step by step.
    neighbors = [loc.id for loc in state.world.locations if loc.id != npc.location]
    workplace = npc.role.workplace
    return DecideContext(
        clock=_clock_view(state),
        situation=state.situation,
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
        today=npc.today.model_copy(deep=True),
    )


def speak_context(
    state: WorldState,
    settings: SimSettings,
    npc: NpcState,
    partner: NpcState,
    transcript: list[Line],
    turns_left: int,
    topic: str | None,
    proposal: str | None = None,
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
        situation=state.situation,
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
        places=[
            _location(state, loc.id)
            for loc in state.world.locations
            if loc.id != npc.location
        ],
        proposal=proposal,
    )


def summarize_context(
    state: WorldState,
    conversation_id: str,
    initiator: NpcState,
    target: NpcState,
    topic: str,
    lines: list[SaidLine],
) -> SummarizeContext:
    """A finished conversation, to be summarized for both people."""
    return SummarizeContext(
        clock=_clock_view(state),
        conversation_id=conversation_id,
        location=_location(state, initiator.location),
        initiator=Named(id=initiator.id, name=initiator.name),
        target=Named(id=target.id, name=target.name),
        topic=topic,
        lines=lines,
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
        situation=state.situation,
        card=npc.card,
        role=npc.role,
        memories=[memory for memory in new if memory.id in kept],
        people=[_person(npc, o) for o in state.npcs.values() if o.id != npc.id],
        intentions=npc.active_intentions,
        locations=[_location(state, loc.id) for loc in state.world.locations],
    )


def interview_context(
    state: WorldState, settings: SimSettings, npc: NpcState, question: str, about: str
) -> InterviewContext:
    """Everything an NPC knows when it is asked a question. `about` is a name or ""."""
    # An answer may draw on the whole story, not on one moment.
    retrieval = settings.retrieval.model_copy(update={"top_k": INTERVIEW_MEMORIES})
    wider = settings.model_copy(update={"retrieval": retrieval})
    query = f"{question} {about}"
    return InterviewContext(
        clock=_clock_view(state),
        situation=state.situation,
        card=npc.card,
        role=npc.role,
        people=[_person(npc, o) for o in state.npcs.values() if o.id != npc.id],
        memories=_memories(state, wider, npc, query, npc.memories.entries),
        intentions=npc.active_intentions,
        plan=npc.plan,
        question=question,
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
        hour=state.clock.hour(state.tick),
    )


def _location(state: WorldState, location: str) -> Named:
    return Named(id=location, name=state.location_name(location))


def _person(npc: NpcState, other: NpcState, doing: str | None = None) -> PersonView:
    opinion = npc.opinions[other.id]
    return PersonView(
        id=other.id,
        name=other.name,
        role=other.role.name,
        affinity=opinion.affinity,
        note=opinion.note,
        doing=doing,
    )


def _doing(state: WorldState, npc: NpcState) -> str | None:
    """What someone present is seen doing. An imposed rest looks like idleness."""
    if npc.id in state.talking:
        return f"talking with {state.npcs[state.talking[npc.id]].name}"
    activity = npc.activity
    if activity is None or (activity.type == "task" and not activity.is_chosen):
        return None
    if activity.type == "task" or activity.destination is not None:
        company = [state.npcs[other].name for other in activity.companions]
        return activity.label + (f" with {' and '.join(company)}" if company else "")
    return {"talk_to": "talking", "go_to": "walking", "sleep": "sleeping"}[
        activity.type
    ]


def _known_people(
    state: WorldState, npc: NpcState, exclude: list[str]
) -> list[PersonView]:
    """Opinions are always in the prompt, except those that say nothing."""
    people = [_person(npc, o) for o in state.npcs.values() if o.id not in exclude]
    return [person for person in people if person.affinity != 0]

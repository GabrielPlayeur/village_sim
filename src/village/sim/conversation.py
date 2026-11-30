"""Bounded NPC-to-NPC conversations, advanced in lockstep to batch LLM calls."""

from dataclasses import dataclass, field

from village.agents.contexts import speak_context
from village.agents.controller import Speech
from village.models.contexts import Line, SpeakContext
from village.models.provenance import Provenance
from village.sim.perception import remember, witness
from village.sim.simulation import Simulation
from village.sim.speech import spread_words

CONFRONTATION_IMPORTANCE = 8


@dataclass
class Meeting:
    """A conversation to run this tick. `topic` is set for a confrontation."""

    initiator: str
    target: str
    provenance: Provenance = field(default_factory=Provenance)
    intention_id: str | None = None
    topic: str | None = None


@dataclass
class _Conversation:
    id: str
    meeting: Meeting
    transcript: list[Line] = field(default_factory=list)
    ended_by: str | None = None

    @property
    def people(self) -> list[str]:
        """The first one speaks first."""
        return [self.meeting.initiator, self.meeting.target]

    @property
    def speaker(self) -> str:
        return self.people[len(self.transcript) % 2]

    @property
    def listener(self) -> str:
        return self.people[(len(self.transcript) + 1) % 2]


async def run_conversations(sim: Simulation, meetings: list[Meeting]) -> None:
    """Run all conversations of the tick until each one ends."""
    conversations = [
        _Conversation(f"conv_{sim.tick}_{n}", meeting)
        for n, meeting in enumerate(meetings, start=1)
    ]
    for conversation in conversations:
        _start(sim, conversation)
    for turn in range(sim.settings.max_turns):
        active = [c for c in conversations if c.ended_by is None]
        if not active:
            break
        turns_left = sim.settings.max_turns - turn
        contexts = [_context(sim, c, turns_left) for c in active]
        speeches = await sim.controller.speak(contexts)
        for conversation, context, speech in zip(active, contexts, speeches):
            _say(sim, conversation, context, speech)
    for conversation in conversations:
        _end(sim, conversation)


def _start(sim: Simulation, conversation: _Conversation) -> None:
    meeting, people = conversation.meeting, conversation.people
    location = sim.state.npcs[meeting.initiator].location
    sim.events.emit(
        sim.tick,
        "conversation_started",
        people,
        conversation_id=conversation.id,
        location=location,
        is_confrontation=meeting.topic is not None,
    )
    if meeting.topic is not None:
        _start_confrontation(sim, conversation, location)
        return
    # Bystanders see people talking but do not overhear, so every piece of
    # information travels through an explicit speaker and listener.
    names = " and ".join(sim.state.npcs[person].name for person in people)
    witness(
        sim,
        location,
        f"{names} talked together.",
        meeting.initiator,
        tuple(people),
        seed_ids=meeting.provenance.seed_ids,
    )


def _start_confrontation(
    sim: Simulation, conversation: _Conversation, location: str
) -> None:
    """A confrontation is loud: everyone around learns what it is about."""
    meeting = conversation.meeting
    initiator = sim.state.npcs[meeting.initiator]
    target = sim.state.npcs[meeting.target]
    about, seeds = f"about this: {meeting.topic}", meeting.provenance.seed_ids
    level = CONFRONTATION_IMPORTANCE
    witnesses = witness(
        sim,
        location,
        f"{initiator.name} confronted {target.name} {about}",
        initiator.id,
        (initiator.id, target.id),
        level,
        seed_ids=seeds,
    )
    for npc, text in (
        (initiator, f"I confronted {target.name} {about}"),
        (target, f"{initiator.name} confronted me {about}"),
    ):
        kind = "own_action" if npc is initiator else "observation"
        remember(sim, npc, kind, text, initiator.id, level, seed_ids=seeds)
    sim.events.emit(
        sim.tick,
        "confront_start",
        conversation.people,
        conversation_id=conversation.id,
        topic=meeting.topic,
        witnesses=witnesses,
        intention_id=meeting.intention_id,
        **meeting.provenance.model_dump(),
    )


def _context(
    sim: Simulation, conversation: _Conversation, turns_left: int
) -> SpeakContext:
    npcs = sim.state.npcs
    return speak_context(
        sim.state,
        sim.settings,
        npcs[conversation.speaker],
        npcs[conversation.listener],
        conversation.transcript,
        turns_left,
        conversation.meeting.topic,
    )


def _say(
    sim: Simulation, conversation: _Conversation, context: SpeakContext, speech: Speech
) -> None:
    speaker = sim.state.npcs[conversation.speaker]
    listener = sim.state.npcs[conversation.listener]
    # The initiator speaks for the reason it came; the target did not choose to talk.
    came_for_it = speaker.id == conversation.meeting.initiator
    reason = conversation.meeting.provenance.seed_ids if came_for_it else []
    spread_words(
        sim,
        speaker,
        listener,
        context,
        speech,
        reason,
        conversation_id=conversation.id,
        turn=len(conversation.transcript) + 1,
    )
    line = Line(speaker=speaker.name, text=speech.output.utterance)
    conversation.transcript.append(line)
    if speech.output.end_conversation:
        conversation.ended_by = speaker.id


def _end(sim: Simulation, conversation: _Conversation) -> None:
    sim.events.emit(
        sim.tick,
        "conversation_ended",
        conversation.people,
        conversation_id=conversation.id,
        turns=len(conversation.transcript),
        why="ended_by_speaker" if conversation.ended_by else "turn_limit",
        ended_by=conversation.ended_by,
    )

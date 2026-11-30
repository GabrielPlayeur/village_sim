"""Bounded NPC-to-NPC conversations, advanced in lockstep to batch LLM calls."""

from dataclasses import dataclass, field

from village.agents.contexts import speak_context
from village.agents.controller import Speech
from village.models.contexts import Line, SpeakContext
from village.sim.deciding import Meeting
from village.sim.perception import remember, witness
from village.sim.simulation import Simulation


@dataclass
class _Conversation:
    id: str
    people: tuple[str, str]  # the first one speaks first
    transcript: list[Line] = field(default_factory=list)
    ended_by: str | None = None

    @property
    def speaker(self) -> str:
        return self.people[len(self.transcript) % 2]

    @property
    def listener(self) -> str:
        return self.people[(len(self.transcript) + 1) % 2]


async def run_conversations(sim: Simulation, meetings: list[Meeting]) -> None:
    """Run all conversations of the tick until each one ends."""
    conversations = [
        _Conversation(f"conv_{sim.tick}_{n}", (meeting.initiator, meeting.target))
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
        for conversation, speech in zip(active, await sim.controller.speak(contexts)):
            _say(sim, conversation, speech)
    for conversation in conversations:
        _end(sim, conversation)


def _start(sim: Simulation, conversation: _Conversation) -> None:
    people = list(conversation.people)
    location = sim.state.npcs[people[0]].location
    sim.events.emit(
        sim.tick,
        "conversation_started",
        people,
        conversation_id=conversation.id,
        location=location,
    )
    # Bystanders see people talking but do not overhear, so every piece of
    # information travels through an explicit speaker and listener.
    names = " and ".join(sim.state.npcs[person].name for person in people)
    witness(sim, location, f"{names} talked together.", people[0], tuple(people))


def _context(
    sim: Simulation, conversation: _Conversation, turns_left: int
) -> SpeakContext:
    npcs = sim.state.npcs
    return speak_context(
        sim.state,
        sim.clock,
        sim.settings,
        npcs[conversation.speaker],
        npcs[conversation.listener],
        conversation.transcript,
        turns_left,
        sim.tick,
    )


def _say(sim: Simulation, conversation: _Conversation, speech: Speech) -> None:
    speaker = sim.state.npcs[conversation.speaker]
    listener = sim.state.npcs[conversation.listener]
    output = speech.output
    sim.events.emit(
        sim.tick,
        "utterance",
        [speaker.id, listener.id],
        conversation_id=conversation.id,
        turn=len(conversation.transcript) + 1,
        text=output.utterance,
        emotion=output.emotion,
        call_id=speech.call_id,
    )
    remember(
        sim,
        listener,
        "heard",
        f"{speaker.name} told me: {output.utterance}",
        speaker.id,
    )
    remember(
        sim,
        speaker,
        "conversation",
        f"I told {listener.name}: {output.utterance}",
        speaker.id,
    )
    conversation.transcript.append(Line(speaker=speaker.name, text=output.utterance))
    if output.end_conversation:
        conversation.ended_by = speaker.id


def _end(sim: Simulation, conversation: _Conversation) -> None:
    sim.events.emit(
        sim.tick,
        "conversation_ended",
        list(conversation.people),
        conversation_id=conversation.id,
        turns=len(conversation.transcript),
        why="ended_by_speaker" if conversation.ended_by else "turn_limit",
        ended_by=conversation.ended_by,
    )

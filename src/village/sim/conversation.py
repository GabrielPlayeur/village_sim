"""Bounded NPC-to-NPC conversations, advanced in lockstep to batch LLM calls."""

from dataclasses import dataclass, field

from village.agents.contexts import speak_context, summarize_context
from village.agents.controller import Speech
from village.models.activity import Agreement, Talk
from village.models.contexts import Line, SaidLine, SpeakContext
from village.models.llm_io import Action, Proposal
from village.models.provenance import Provenance
from village.sim.perception import remember
from village.sim.simulation import Simulation
from village.sim.speech import (
    Said,
    remember_conversation,
    speak_to_everyone,
    spread_words,
)
from village.world.actions import EVERYONE, audience, check

MAX_SUMMARY_WORDS = 60  # asked for 50; beyond 60, cut after the last full sentence


@dataclass
class Meeting:
    """A conversation to run this tick."""

    initiator: str
    target: str
    topic: str
    provenance: Provenance = field(default_factory=Provenance)
    intention_id: str | None = None


@dataclass
class _Conversation:
    id: str
    meeting: Meeting
    transcript: list[Line] = field(default_factory=list)
    said: list[Said] = field(default_factory=list)
    ended_by: str | None = None
    # A joint action proposed by the last speaker, which the next line answers.
    proposal: Action | None = None
    proposed_by: str | None = None
    proposal_line: str = ""
    agreed: bool = False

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
    """Run all conversations of the tick until each one ends, and the lines said to
    everyone."""
    await _speak_to_everyone(sim, [m for m in meetings if m.target == EVERYONE])
    conversations = [
        _Conversation(f"conv_{sim.tick}_{n}", meeting)
        for n, meeting in enumerate(
            [m for m in meetings if m.target != EVERYONE], start=1
        )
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
    summaries = await _summarize(sim, conversations)
    for conversation in conversations:
        _end(sim, conversation, *summaries.get(conversation.id, (None, None)))


async def _speak_to_everyone(sim: Simulation, meetings: list[Meeting]) -> None:
    """One line each, a public word, not a conversation. At one place, the speakers
    take turns and each hears the lines said before: seven people speaking at once
    never answered each other. Places are batched together. Those who walked away in
    the meantime do not hear it; with nobody left, nothing is said."""
    npcs = sim.state.npcs
    for meeting in [m for m in meetings if not audience(sim.state, npcs[m.initiator])]:
        meetings.remove(meeting)
        speaker = npcs[meeting.initiator]
        text = "I wanted to speak to everyone, but they had all gone."
        remember(sim, speaker, "own_action", text, speaker.id)
    by_place: dict[str, list[Meeting]] = {}
    for meeting in meetings:
        by_place.setdefault(npcs[meeting.initiator].location, []).append(meeting)
    said: dict[str, list[Line]] = {place: [] for place in by_place}
    hour = sim.clock.hour(sim.tick)
    for turn in range(max(map(len, by_place.values()), default=0)):
        batch = [(p, ms[turn]) for p, ms in by_place.items() if turn < len(ms)]
        contexts = [
            speak_context(
                sim.state, sim.settings, npcs[m.initiator], None, said[p], 1, m.topic
            )
            for p, m in batch
        ]
        speeches = await sim.controller.speak(contexts)
        for (place, meeting), context, speech in zip(batch, contexts, speeches):
            speaker = npcs[meeting.initiator]
            talk = Talk(with_name="everyone here", topic=meeting.topic, hour=hour)
            speaker.today.talks.append(talk)
            speak_to_everyone(
                sim,
                speaker,
                context,
                speech,
                meeting.provenance.seed_ids,
                conversation_id=None,
                turn=1,
                topic=meeting.topic,
                intention_id=meeting.intention_id,
            )
            said[place].append(Line(speaker=speaker.name, text=speech.output.utterance))


async def _summarize(
    sim: Simulation, conversations: list[_Conversation]
) -> dict[str, tuple[str | None, str | None]]:
    """One summarize call per conversation long enough, all in one batch. Returns the
    summary (None if it failed: the conversation is then kept word for word) and the
    call id, per conversation."""
    long = [c for c in conversations if len(c.said) >= sim.settings.summary_min_lines]
    if not long:
        return {}
    npcs = sim.state.npcs
    contexts = [
        summarize_context(
            sim.state,
            c.id,
            npcs[c.meeting.initiator],
            npcs[c.meeting.target],
            c.meeting.topic,
            [
                SaidLine(speaker=npcs[s.speaker].name, text=s.text, whisper=s.whisper)
                for s in c.said
            ],
        )
        for c in long
    ]
    results = await sim.controller.summarize(contexts)
    return {
        c.id: (shorten(r.output.summary) or None if r.valid else None, r.call_id)
        for c, r in zip(long, results)
    }


def shorten(summary: str, limit: int = MAX_SUMMARY_WORDS) -> str:
    """At most `limit` words, cut after the last full sentence that fits. Models often
    write longer than asked, and a summary is shown in many later prompts."""
    words = summary.split()
    if len(words) <= limit:
        return " ".join(words)
    kept = " ".join(words[:limit])
    end = max(kept.rfind(mark) for mark in (". ", "! ", "? "))
    return kept[: end + 1] if end > 0 else kept + "..."


def _start(sim: Simulation, conversation: _Conversation) -> None:
    meeting = conversation.meeting
    hour = sim.clock.hour(sim.tick)
    first, second = conversation.people
    for npc, other in ((first, second), (second, first)):
        talk = Talk(
            with_name=sim.state.npcs[other].name, topic=meeting.topic, hour=hour
        )
        sim.state.npcs[npc].today.talks.append(talk)
    sim.events.emit(
        sim.tick,
        "conversation_started",
        conversation.people,
        conversation_id=conversation.id,
        location=sim.state.npcs[meeting.initiator].location,
        topic=meeting.topic,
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
        None if conversation.transcript else conversation.meeting.topic,
        _describe(sim, conversation),
    )


def _describe(sim: Simulation, conversation: _Conversation) -> str | None:
    """The proposal the next speaker must answer, in words."""
    action = conversation.proposal
    if action is None or conversation.proposed_by is None:
        return None
    who = sim.state.npcs[conversation.proposed_by].name
    if action.type == "go_to":
        place = sim.state.location_name(action.location or "")
        return f"{who} proposes that you go to {place} together, right after this."
    return (
        f"{who} proposes that you spend {action.duration}h {action.task} together, "
        "right after this."
    )


def _proposed(sim: Simulation, speaker, listener, proposal: Proposal) -> Action | None:
    """The joint action a line proposes, if it is legal for the speaker. The partner
    is here by definition, and only busy talking with the speaker."""
    alone = Action(**proposal.model_dump())
    if check(sim.state, speaker, alone) is not None:
        return None
    return alone.model_copy(update={"companions": [listener.id]})


def _say(
    sim: Simulation, conversation: _Conversation, context: SpeakContext, speech: Speech
) -> None:
    speaker = sim.state.npcs[conversation.speaker]
    listener = sim.state.npcs[conversation.listener]
    # The initiator speaks for the reason it came; the target did not choose to talk.
    came_for_it = speaker.id == conversation.meeting.initiator
    reason = conversation.meeting.provenance.seed_ids if came_for_it else []
    said = spread_words(
        sim,
        speaker,
        listener,
        context,
        speech,
        reason,
        conversation_id=conversation.id,
        turn=len(conversation.transcript) + 1,
        propose=speech.output.propose and speech.output.propose.model_dump(),
        come_along=speech.output.come_along,
    )
    conversation.said.append(said)
    output = speech.output
    line = Line(speaker=speaker.name, text=output.utterance)
    conversation.transcript.append(line)
    if conversation.proposal is not None and output.come_along:
        assert conversation.proposed_by is not None
        conversation.ended_by, conversation.agreed = speaker.id, True
        # Agreed: the conversation is over, and the next tick is already chosen.
        deal = Agreement(
            action=conversation.proposal,
            leader=conversation.proposed_by,
            tick=sim.tick,
            call_id=speech.call_id,
            proposal=conversation.proposal_line,
        )
        for npc in (speaker, listener):
            npc.agreement = deal
            npc.paused = None
        conversation.proposal = None
        return
    conversation.proposal = None
    if output.propose is not None:
        conversation.proposal = _proposed(sim, speaker, listener, output.propose)
        conversation.proposed_by = speaker.id
        conversation.proposal_line = output.utterance
    # A proposal waits for its answer.
    if output.end_conversation and conversation.proposal is None:
        conversation.ended_by = speaker.id


def _end(
    sim: Simulation,
    conversation: _Conversation,
    summary: str | None,
    summary_call_id: str | None,
) -> None:
    meeting = conversation.meeting
    remember_conversation(
        sim,
        meeting.initiator,
        meeting.target,
        meeting.topic,
        conversation.said,
        summary,
    )
    sim.events.emit(
        sim.tick,
        "conversation_ended",
        conversation.people,
        conversation_id=conversation.id,
        turns=len(conversation.transcript),
        why="agreed"
        if conversation.agreed
        else "ended_by_speaker"
        if conversation.ended_by
        else "turn_limit",
        ended_by=conversation.ended_by,
        summary=summary,
        summary_call_id=summary_call_id,
    )

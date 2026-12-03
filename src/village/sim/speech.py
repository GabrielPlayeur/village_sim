"""What a conversation changes: who hears it, and what they remember of it.

There are no rumors as such. A line carries the starting facts (seeds) of the memories its
speaker says it comes from, and of the reason the conversation was started for; everyone
who catches it remembers it with those seeds. That is how the spread of a fact is traced.

Each line is logged as it is said, but memories are written once, when the conversation
ends: one memory per participant, and, for each bystander, one memory with only the lines
that told them something new or named them, word for word. Participants keep a summary of
the conversation (a `summarize` call), or the whole exchange if it was short or the summary
failed. A memory per line, or whole transcripts, would fill everybody's memory with talk,
and talk would then be all their prompts show.
"""

from dataclasses import dataclass
from typing import Any

from village.agents.controller import Speech
from village.agents.provenance import still_mentioned
from village.models.contexts import SpeakContext
from village.models.memory import NEWS_IMPORTANCE, MemoryEntry, MemoryKind
from village.models.provenance import merge
from village.sim.perception import remember
from village.sim.simulation import Simulation
from village.world.state import NpcState

NOTICED_WHISPER_IMPORTANCE = 4
MAX_OVERHEARD_LINES = 2  # a bystander keeps the lines that matter most to it
# Overhearing people talk about oneself: worth keeping, not worth an interruption (the
# default interrupt_importance is 7). At 8, one talk at the tavern set off the next.
OWN_NAME_IMPORTANCE = 6
# A line said to everyone: below the interruption threshold too, even when it brings a
# fact. Otherwise the whole room is interrupted at once, everyone turns to the speaker,
# and all but one lose the race: a cascade of talk_to and second tries.
PUBLIC_IMPORTANCE = 6


@dataclass
class Said:
    """One line, as the people around remember it."""

    speaker: str
    text: str
    whisper: bool
    seeds: list[str]


def spread_words(
    sim: Simulation,
    speaker: NpcState,
    listener: NpcState,
    context: SpeakContext,
    speech: Speech,
    reason_seeds: list[str],
    **event_fields: Any,
) -> Said:
    """Log the line, and return what people will remember of it."""
    said = speech.output
    cited, unknown, seeds = _sources(sim, context, speech, reason_seeds)
    around = [npc.id for npc in _bystanders(sim, speaker, listener)]
    sim.events.emit(
        sim.tick,
        "utterance",
        [speaker.id, listener.id],
        text=said.utterance,
        emotion=said.emotion,
        whisper=said.whisper,
        location=speaker.location,
        overheard_by=[] if said.whisper else around,
        noticed_by=around if said.whisper else [],
        because_memory_ids=[memory.id for memory in cited],
        seed_ids=seeds,
        call_id=speech.call_id,
        dropped={"unknown_memory": unknown} if unknown else {},
        **event_fields,
    )
    return Said(speaker.id, said.utterance, said.whisper, seeds)


def speak_to_everyone(
    sim: Simulation,
    speaker: NpcState,
    context: SpeakContext,
    speech: Speech,
    reason_seeds: list[str],
    **event_fields: Any,
) -> None:
    """One line said aloud to all who are here: everyone hears it in full, as said to
    them, and remembers it at once. Nobody answers in this hour."""
    said = speech.output
    cited, unknown, seeds = _sources(sim, context, speech, reason_seeds)
    hearers = [sim.state.npcs[person.id] for person in context.audience]
    sim.events.emit(
        sim.tick,
        "utterance",
        [speaker.id, *[npc.id for npc in hearers]],
        text=said.utterance,
        emotion=said.emotion,
        whisper=False,
        to_everyone=True,
        location=speaker.location,
        heard_by=[npc.id for npc in hearers],
        overheard_by=[],
        noticed_by=[],
        because_memory_ids=[memory.id for memory in cited],
        seed_ids=seeds,
        call_id=speech.call_id,
        dropped={"unknown_memory": unknown} if unknown else {},
        **event_fields,
    )
    place = sim.state.location_name(speaker.location)
    words = f'"{said.utterance}"'
    remember(
        sim,
        speaker,
        "conversation",
        f"I said to everyone at {place}: {words}",
        speaker.id,
        seed_ids=seeds,
    )
    for npc in hearers:
        news = bool(set(seeds) - _known_seeds(npc))
        remember(
            sim,
            npc,
            "heard",
            f"{speaker.name} said to everyone at {place}: {words}",
            speaker.id,
            PUBLIC_IMPORTANCE if news else None,
            seed_ids=seeds,
        )


def _sources(
    sim: Simulation, context: SpeakContext, speech: Speech, reason_seeds: list[str]
) -> tuple[list[MemoryEntry], int, list[str]]:
    """The memories a line says it passes on, how many of its ids were unknown, and the
    seeds it carries: those of its sources whose fact its words still speak of.
    Speakers can only draw on what their prompt showed them."""
    shown = {memory.id: memory for memory in context.memories}
    asked = speech.output.because_memory_ids
    cited = [shown[i] for i in asked if i in shown]
    seeds = merge(reason_seeds, *[memory.seed_ids for memory in cited])
    seeds = still_mentioned(seeds, speech.output.utterance, sim.facts)
    return cited, len(set(asked) - set(shown)), seeds


def remember_conversation(
    sim: Simulation,
    initiator: str,
    target: str,
    topic: str,
    lines: list[Said],
    summary: str | None = None,
) -> None:
    """Called once a conversation is over. Seeds and importance come from the lines,
    whatever the summary says."""
    if not lines:
        return
    first, second = sim.state.npcs[initiator], sim.state.npcs[target]
    bystanders = _bystanders(sim, first, second)
    _remember_talk(
        sim,
        first,
        second,
        f"I went to talk with {second.name} about {topic}.",
        lines,
        summary,
    )
    _remember_talk(
        sim, second, first, f"{first.name} came to talk with me.", lines, summary
    )
    for npc in bystanders:
        _overhear(sim, npc, first, second, lines)


def _bystanders(sim: Simulation, a: NpcState, b: NpcState) -> list[NpcState]:
    """Who is awake close enough to catch a line."""
    present = sim.state.at(a.location, (a.id, b.id))
    return [npc for npc in present if not npc.is_asleep]


def _known_seeds(npc: NpcState) -> set[str]:
    return {seed for entry in npc.memories.entries for seed in entry.seed_ids}


def _lines(sim: Simulation, lines: list[Said], me: str | None = None) -> str:
    """The exchange as quoted speech: `Me` for the one who remembers it."""
    quoted = []
    for line in lines:
        who = "Me" if line.speaker == me else sim.state.npcs[line.speaker].name
        how = " (whispering)" if line.whisper else ""
        quoted.append(f'{who}{how}: "{line.text}"')
    return " ".join(quoted)


def _remember_talk(
    sim: Simulation,
    npc: NpcState,
    other: NpcState,
    opening: str,
    lines: list[Said],
    summary: str | None,
) -> None:
    """News matters more than what one already knew, and whispered news most."""
    known = _known_seeds(npc)
    heard = [line for line in lines if line.speaker == other.id]
    news = [line for line in heard if set(line.seeds) - known]
    kind: MemoryKind = "conversation"
    if any(line.whisper for line in news):
        kind = "whispered"
    elif heard:
        kind = "heard"
    importance = NEWS_IMPORTANCE[kind] if news else None
    seeds = merge(*[line.seeds for line in lines])
    text = f"{opening} {summary or _lines(sim, lines, npc.id)}"
    remember(sim, npc, kind, text, other.id, importance, seed_ids=seeds)


def _overhear(
    sim: Simulation, npc: NpcState, first: NpcState, second: NpcState, lines: list[Said]
) -> None:
    """A bystander keeps only what was new to them or named them, at most
    MAX_OVERHEARD_LINES lines (news first, then its name), and notices whispers."""
    known = _known_seeds(npc)
    loud = [line for line in lines if not line.whisper]
    new = [line for line in loud if set(line.seeds) - known]
    named = [line for line in loud if npc.is_named_in(line.text)]
    chosen = [*new, *[line for line in named if line not in new]][:MAX_OVERHEARD_LINES]
    caught = [line for line in loud if any(line is pick for pick in chosen)]
    if caught:
        about_me = any(npc.is_named_in(line.text) for line in caught)
        importance = OWN_NAME_IMPORTANCE if about_me else NEWS_IMPORTANCE["overheard"]
        text = f"I overheard {first.name} and {second.name}: {_lines(sim, caught)}"
        seeds = merge(*[line.seeds for line in caught])
        speaker = caught[0].speaker
        remember(sim, npc, "overheard", text, speaker, importance, seed_ids=seeds)
    whispers = [line for line in lines if line.whisper]
    if whispers:
        speaker = sim.state.npcs[whispers[0].speaker]
        listener = second if speaker.id == first.id else first
        remember(
            sim,
            npc,
            "observation",
            f"{speaker.name} whispered something to {listener.name}.",
            speaker.id,
            NOTICED_WHISPER_IMPORTANCE,
            seed_ids=merge(*[line.seeds for line in whispers]),
        )

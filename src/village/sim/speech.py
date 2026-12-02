"""What one spoken line changes: who hears it, and what they remember of it.

There are no rumors as such. A line carries the starting facts (seeds) of the memories its
speaker says it comes from, and of the reason the conversation was started for; everyone
who catches it remembers it with those seeds. That is how the spread of a fact is traced.
"""

from typing import Any

from village.agents.controller import Speech
from village.models.contexts import SpeakContext
from village.models.memory import NEWS_IMPORTANCE, MemoryKind
from village.models.provenance import merge
from village.sim.perception import remember, witness
from village.sim.simulation import Simulation
from village.world.state import NpcState

KNOWN_NEWS_IMPORTANCE = 4  # overhearing once more a fact one already knows
NOTICED_WHISPER_IMPORTANCE = 4
OWN_NAME_IMPORTANCE = 8  # overhearing people talk about oneself


def spread_words(
    sim: Simulation,
    speaker: NpcState,
    listener: NpcState,
    context: SpeakContext,
    speech: Speech,
    reason_seeds: list[str],
    **event_fields: Any,
) -> None:
    """Log the line, and let everybody around remember what they caught of it."""
    said = speech.output
    # Speakers can only draw on what their prompt showed them.
    shown = {memory.id: memory for memory in context.memories}
    cited = [shown[i] for i in said.because_memory_ids if i in shown]
    unknown = len(set(said.because_memory_ids) - set(shown))
    seeds = merge(reason_seeds, *[memory.seed_ids for memory in cited])
    present = sim.state.at(speaker.location, (speaker.id, listener.id))
    around = [npc.id for npc in present]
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
    text = said.utterance
    if said.whisper:
        own = f"I whispered to {listener.name}: {text}"
        remember(sim, speaker, "conversation", own, speaker.id, seed_ids=seeds)
        heard = f"{speaker.name} whispered to me: {text}"
        _hear(sim, listener, speaker, "whispered", heard, text, seeds)
        witness(
            sim,
            speaker.location,
            f"{speaker.name} whispered something to {listener.name}.",
            speaker.id,
            (speaker.id, listener.id),
            NOTICED_WHISPER_IMPORTANCE,
            seed_ids=seeds,
        )
        return
    own = f"I told {listener.name}: {text}"
    remember(sim, speaker, "conversation", own, speaker.id, seed_ids=seeds)
    heard = f"{speaker.name} told me: {text}"
    _hear(sim, listener, speaker, "heard", heard, text, seeds)
    for npc in present:
        heard = f"{speaker.name} said to {listener.name}: {text}"
        _hear(sim, npc, speaker, "overheard", heard, text, seeds)


def _hear(
    sim: Simulation,
    hearer: NpcState,
    speaker: NpcState,
    kind: MemoryKind,
    memory: str,
    text: str,
    seeds: list[str],
) -> None:
    """News matters more than what one already knew."""
    known = {seed for entry in hearer.memories.entries for seed in entry.seed_ids}
    importance = None
    if set(seeds) - known:
        importance = NEWS_IMPORTANCE[kind]
    elif seeds and kind == "overheard":
        importance = KNOWN_NEWS_IMPORTANCE
    if kind == "overheard" and hearer.is_named_in(text):
        importance = OWN_NAME_IMPORTANCE
    remember(sim, hearer, kind, memory, speaker.id, importance, seed_ids=seeds)

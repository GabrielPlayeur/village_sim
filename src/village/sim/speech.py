"""What one spoken line changes: who hears it, and who learns a rumor from it."""

from typing import Any

from village.agents.controller import Speech
from village.models.contexts import RumorView, SpeakContext
from village.models.memory import RUMOR_IMPORTANCE, MemoryKind, Via
from village.models.provenance import merge
from village.sim.perception import remember, witness
from village.sim.simulation import Simulation
from village.world.state import NpcState

KNOWN_RUMOR_IMPORTANCE = 4  # overhearing once more what one already knows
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
    # Speakers can only pass on what their prompt showed them.
    rumors = {rumor.id: rumor for rumor in context.rumors}
    rumor = rumors.get(said.mentions_rumor or "")
    is_unknown = said.mentions_rumor is not None and rumor is None
    seeds = merge(reason_seeds, [rumor.seed_id] if rumor else [])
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
        mentions_rumor=rumor and rumor.id,
        seed_ids=seeds,
        call_id=speech.call_id,
        dropped={"unknown_rumor": 1} if is_unknown else {},
        **event_fields,
    )
    if said.whisper:
        _whisper(sim, speaker, listener, said.utterance, rumor, seeds)
        return
    text = said.utterance
    own = f"I told {listener.name}: {text}"
    _remember_own(sim, speaker, own, rumor, seeds)
    heard = f"{speaker.name} told me: {text}"
    _hear(sim, listener, speaker, "told", heard, text, rumor, seeds)
    for npc in present:
        heard = f"{speaker.name} said to {listener.name}: {text}"
        _hear(sim, npc, speaker, "overheard", heard, text, rumor, seeds)


def _whisper(
    sim: Simulation,
    speaker: NpcState,
    listener: NpcState,
    text: str,
    rumor: RumorView | None,
    seeds: list[str],
) -> None:
    """Only the listener gets the content; the others see that there is a secret."""
    own = f"I whispered to {listener.name}: {text}"
    _remember_own(sim, speaker, own, rumor, seeds)
    heard = f"{speaker.name} whispered to me: {text}"
    _hear(sim, listener, speaker, "whispered", heard, text, rumor, seeds)
    witness(
        sim,
        speaker.location,
        f"{speaker.name} whispered something to {listener.name}.",
        speaker.id,
        (speaker.id, listener.id),
        NOTICED_WHISPER_IMPORTANCE,
        seed_ids=seeds,
    )


def _remember_own(
    sim: Simulation,
    speaker: NpcState,
    memory: str,
    rumor: RumorView | None,
    seeds: list[str],
) -> None:
    rumor_id = rumor and rumor.id
    remember(
        sim,
        speaker,
        "conversation",
        memory,
        speaker.id,
        seed_ids=seeds,
        rumor_id=rumor_id,
    )


def _hear(
    sim: Simulation,
    hearer: NpcState,
    speaker: NpcState,
    via: Via,
    memory: str,
    text: str,
    rumor: RumorView | None,
    seeds: list[str],
) -> None:
    kinds: dict[Via, MemoryKind] = {"told": "heard", "whispered": "whispered"}
    kind, importance = kinds.get(via, "overheard"), None
    if rumor is not None and _learn(sim, hearer, speaker, via, text, rumor):
        kind, importance = "rumor", RUMOR_IMPORTANCE[via]
    elif rumor is not None and via == "overheard":
        importance = KNOWN_RUMOR_IMPORTANCE
    if via == "overheard" and hearer.is_named_in(text):
        importance = OWN_NAME_IMPORTANCE
    remember(
        sim,
        hearer,
        kind,
        memory,
        speaker.id,
        importance,
        seed_ids=seeds,
        rumor_id=rumor and rumor.id,
    )


def _learn(
    sim: Simulation,
    hearer: NpcState,
    speaker: NpcState,
    via: Via,
    text: str,
    rumor: RumorView,
) -> bool:
    """Record the rumor, or return False if the NPC already knew it."""
    version = sim.state.rumors.learn(
        rumor.id, hearer.id, text, speaker.id, sim.tick, via
    )
    if version is None:
        return False
    sim.events.emit(
        sim.tick, "rumor_learned", [hearer.id], version=version.model_dump()
    )
    return True

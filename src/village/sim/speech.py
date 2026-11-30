"""What one spoken line changes: memories, rumors and known gatherings."""

from typing import Any

from village.agents.controller import Speech
from village.models.contexts import SpeakContext
from village.models.provenance import merge
from village.sim.gatherings import GATHERING_IMPORTANCE, hear
from village.sim.perception import remember
from village.sim.simulation import Simulation
from village.world.state import NpcState


def spread_words(
    sim: Simulation,
    speaker: NpcState,
    listener: NpcState,
    context: SpeakContext,
    speech: Speech,
    reason_seeds: list[str],
    **event_fields: Any,
) -> None:
    """Log the line, and let both sides remember it."""
    text = speech.output.utterance
    rumors = {rumor.id: rumor for rumor in context.rumors}
    gatherings = {gathering.id: gathering for gathering in context.gatherings}
    # Speakers can only pass on what their prompt showed them.
    rumor = rumors.get(speech.output.mentions_rumor or "")
    gathering = gatherings.get(speech.output.mentions_gathering or "")
    dropped = {
        "unknown_rumor": speech.output.mentions_rumor is not None and rumor is None,
        "unknown_gathering": speech.output.mentions_gathering is not None
        and gathering is None,
    }
    sim.events.emit(
        sim.tick,
        "utterance",
        [speaker.id, listener.id],
        text=text,
        emotion=speech.output.emotion,
        mentions_rumor=rumor and rumor.id,
        mentions_gathering=gathering and gathering.id,
        call_id=speech.call_id,
        dropped={reason: 1 for reason, is_dropped in dropped.items() if is_dropped},
        **event_fields,
    )
    links: dict[str, Any] = {
        "seed_ids": merge(
            reason_seeds,
            [rumor.seed_id] if rumor else [],
            gathering.seed_ids if gathering else [],
        ),
        "rumor_id": rumor and rumor.id,
        "gathering_id": gathering and gathering.id,
    }
    remember(
        sim,
        speaker,
        "conversation",
        f"I told {listener.name}: {text}",
        speaker.id,
        **links,
    )
    is_new_rumor = rumor is not None and _learn_rumor(
        sim, listener, speaker, rumor.id, text
    )
    is_news = gathering is not None and hear(
        sim, gathering.id, listener.id, speaker.id, speech.call_id
    )
    remember(
        sim,
        listener,
        "rumor" if is_new_rumor else "heard",
        f"{speaker.name} told me: {text}",
        speaker.id,
        GATHERING_IMPORTANCE if is_news and not is_new_rumor else None,
        **links,
    )


def _learn_rumor(
    sim: Simulation, listener: NpcState, speaker: NpcState, rumor_id: str, text: str
) -> bool:
    version = sim.state.rumors.learn(rumor_id, listener.id, text, speaker.id, sim.tick)
    if version is None:
        return False
    sim.events.emit(
        sim.tick, "rumor_learned", [listener.id], version=version.model_dump()
    )
    return True

"""The nightly reflection of every NPC."""

from village.agents.contexts import reflect_context
from village.agents.reflection import ReflectionResult, apply_reflection
from village.recording.event_log import write_affinity
from village.sim.simulation import Simulation
from village.world.state import NpcState


async def reflect_step(sim: Simulation) -> None:
    """One batched reflect call per NPC, then save the social graph."""
    npcs = list(sim.state.npcs.values())
    contexts = [
        reflect_context(sim.state, sim.clock, sim.settings, npc, sim.tick)
        for npc in npcs
    ]
    reflections = await sim.controller.reflect(contexts)
    for npc, context, reflection in zip(npcs, contexts, reflections):
        if reflection.valid:
            result = apply_reflection(npc, context, reflection.output, sim.clock)
            npc.reflected_count = len(npc.memories.entries)
        else:
            # A failed call must not erase who the NPC is: opinions and intentions
            # stay, and tonight's memories wait for the next reflection.
            npc.plan = []
            result = ReflectionResult()
        _emit(sim, npc, reflection.call_id, reflection.valid, result)
    write_affinity(sim.run_dir, sim.state, sim.clock.day(sim.tick))


def _emit(
    sim: Simulation, npc: NpcState, call_id: str, valid: bool, result: ReflectionResult
) -> None:
    sim.events.emit(
        sim.tick,
        "reflect",
        [npc.id],
        call_id=call_id,
        valid=valid,
        opinion_changes=result.opinion_changes,
        intentions=[i.model_dump() for i in npc.intentions if i.active],
        plan=[slot.model_dump() for slot in npc.plan],
        dropped={reason: n for reason, n in result.dropped.items() if n},
    )

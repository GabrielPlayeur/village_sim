"""Night: NPCs walk home and sleep. Code drives them, so no LLM call is made."""

from village.sim.activities import end_activity, start_activity
from village.sim.simulation import Simulation
from village.world.state import NpcState


def run_night_tick(sim: Simulation) -> None:
    """One tick of walking home or sleeping for everybody."""
    for npc in sim.state.npcs.values():
        # Nobody may be interrupted at night, but news must still matter at dawn.
        npc.pending_triggers = [t for t in npc.pending_triggers if t.type != "arrival"]
        if sim.clock.starts_night(sim.tick):
            end_activity(sim, npc)
        if not npc.is_asleep:
            _head_home(sim, npc)


def _head_home(sim: Simulation, npc: NpcState) -> None:
    step = sim.graph.next_step(npc.location, npc.card.home)
    if step is None:
        start_activity(sim, npc, "sleep", sim.clock.next_dawn(sim.tick) - sim.tick)
        sim.events.emit(sim.tick, "sleep_started", [npc.id], location=npc.location)
    else:
        npc.location = step
        start_activity(sim, npc, "go_to")

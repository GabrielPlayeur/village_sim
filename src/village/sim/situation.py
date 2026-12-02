"""Give the starting facts of an event to the people who know them."""

from village.models.content import Fact
from village.sim.perception import remember
from village.sim.simulation import Simulation

BACKGROUND = "background"


def give_facts(sim: Simulation) -> None:
    """Called once, before the first tick. Nothing comes from outside afterwards."""
    for fact in sim.config.scenario.facts:
        _give(sim, fact)
    for npc in sim.state.npcs.values():
        # Everybody decides at the first tick anyway. As a trigger, a fact would count
        # as the cause of that first action, whatever it is.
        npc.pending_triggers.clear()


def _give(sim: Simulation, fact: Fact) -> None:
    """A fact is a memory; whoever hears it later gets a memory with the same seed."""
    sim.events.emit(
        sim.tick, "fact_given", fact.known_by, seed_id=fact.seed_id, text=fact.text
    )
    for npc_id in fact.known_by:
        remember(
            sim,
            sim.state.npcs[npc_id],
            "background",
            fact.text,
            BACKGROUND,
            seed_ids=[fact.seed_id],
        )

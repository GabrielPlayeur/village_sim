"""Give the starting facts of a scenario to the people who know them."""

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
    rumor = sim.state.rumors.create(fact.seed_id, fact.text)
    sim.events.emit(
        sim.tick,
        "fact_given",
        fact.known_by,
        seed_id=fact.seed_id,
        rumor_id=rumor.id,
        text=fact.text,
    )
    for npc_id in fact.known_by:
        version = sim.state.rumors.learn(
            rumor.id, npc_id, fact.text, BACKGROUND, sim.tick, "start"
        )
        if version is not None:
            sim.events.emit(
                sim.tick, "rumor_learned", [npc_id], version=version.model_dump()
            )
        remember(
            sim,
            sim.state.npcs[npc_id],
            "background",
            fact.text,
            BACKGROUND,
            seed_ids=[fact.seed_id],
            rumor_id=rumor.id,
        )

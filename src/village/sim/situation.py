"""Give the starting facts of an event to the people who know them, and the news of its
schedule to everybody when its hour comes."""

from village.models.content import Fact
from village.sim.perception import remember
from village.sim.simulation import Simulation
from village.world.state import situation_at

BACKGROUND = "background"


def give_facts(sim: Simulation) -> None:
    """Called once, before the first tick. Afterwards only the schedule adds news."""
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


def announce(sim: Simulation) -> None:
    """The beats of this hour (the festival begins): the news joins the situation, and
    everybody hears it at once, wherever they are, as something to act on now."""
    clock, scenario = sim.clock, sim.config.scenario
    due = [b for b in scenario.schedule if clock.tick_at(b.day, b.hour) == sim.tick]
    if not due:
        return
    npcs = list(sim.state.npcs.values())
    sim.state.situation = situation_at(sim.config, npcs, sim.tick)
    for beat in due:
        sim.events.emit(sim.tick, "announced", [npc.id for npc in npcs], news=beat.news)
        for npc in npcs:
            # Background: it does not fade, and it is above the interruption level.
            remember(sim, npc, "background", beat.news, "schedule")

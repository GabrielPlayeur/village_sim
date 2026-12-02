"""Walking: to any place, one step of the village graph per tick, alone or together.

`go_to` names a destination anywhere in the village. The walkers take the first step at
once and the others at the start of the following ticks; they decide again once they are
there, unless something on the way interrupts them. `go_to` with a target brings along
someone the walker has just talked with: talking is how people agree to go somewhere
together, and without this they could only keep talking about it.
"""

from village.sim.activities import notice_tasks, start_activity
from village.sim.perception import remember, witness
from village.sim.simulation import Simulation
from village.sim.triggers import queue_arrival
from village.world.state import NpcState


def set_off(
    sim: Simulation,
    walkers: list[NpcState],
    destination: str,
    seeds: list[str],
    intention_id: str | None = None,
) -> None:
    """Start a walk: the first step now, one more at the start of each next tick."""
    steps = sim.state.graph.distance(walkers[0].location, destination)
    label = f"walking to {sim.state.location_name(destination)}"
    _step(sim, walkers, destination, seeds)
    for npc in walkers:
        others = [w.id for w in walkers if w is not npc]
        start_activity(
            sim,
            npc,
            "go_to",
            steps,
            task=label,
            destination=destination,
            companions=others,
            seed_ids=seeds,
            intention_id=intention_id,
        )


def walk_on(sim: Simulation) -> None:
    """At the start of a tick, everybody on the way takes one more step, together."""
    moved: set[str] = set()
    for npc in sim.state.npcs.values():
        walk = npc.activity
        if npc.id in moved or walk is None or walk.type != "go_to":
            continue
        if npc.agreement is not None:
            continue  # stops here: it agreed to something else
        if walk.destination is None or npc.location == walk.destination:
            continue
        group = [npc] + [
            sim.state.npcs[other]
            for other in walk.companions
            if _walks_with(sim.state.npcs[other], npc)
        ]
        _step(sim, group, walk.destination, walk.seed_ids)
        moved |= {walker.id for walker in group}


def _walks_with(other: NpcState, npc: NpcState) -> bool:
    """Still on the same walk: same place, same destination, not interrupted since."""
    walk = other.activity
    return (
        walk is not None
        and walk.type == "go_to"
        and other.location == npc.location
        and npc.activity is not None
        and walk.destination == npc.activity.destination
        and walk.start_tick == npc.activity.start_tick
    )


def _step(
    sim: Simulation, walkers: list[NpcState], destination: str, seeds: list[str]
) -> None:
    """Everyone in the group moves one place toward the destination, and is seen."""
    start = walkers[0].location
    here = sim.state.graph.next_step(start, destination)
    assert here is not None
    names = [walker.name for walker in walkers]
    ids = tuple(walker.id for walker in walkers)
    origin, place = sim.state.location_name(start), sim.state.location_name(here)
    goal = sim.state.location_name(destination)
    for walker in walkers:
        walker.location = here
    for walker in walkers:
        others = [w.name for w in walkers if w is not walker]
        company = f" with {_and(others)}" if others else ""
        text = f"I went from {origin} to {place}{company}."
        remember(sim, walker, "own_action", text, walker.id, seed_ids=seeds)
    who = _and(names)
    witness(sim, start, f"{who} left for {goal}.", ids[0], ids, seed_ids=seeds)
    witness(sim, here, f"{who} arrived from {origin}.", ids[0], ids, seed_ids=seeds)
    for walker in walkers:
        notice_tasks(sim, walker)
        queue_arrival(sim, walker, exclude=ids)


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"

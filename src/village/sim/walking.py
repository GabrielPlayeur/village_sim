"""Walking: to any place, alone or together, in one tick.

`go_to` names a destination anywhere in the village. The village is small: whatever the
distance, the walkers are there within the hour, and decide again at the next tick. They
are seen leaving, passing by the places on the way, and arriving. `go_to` with companions
brings along those who agreed to come (see `sim/deciding.py`).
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
    """Walk the whole way now; the walk takes the rest of the tick."""
    start = walkers[0].location
    path = [start]
    while (step := sim.state.graph.next_step(path[-1], destination)) is not None:
        path.append(step)
    ids = tuple(walker.id for walker in walkers)
    origin, goal = (sim.state.location_name(p) for p in (start, destination))
    passed = [sim.state.location_name(p) for p in path[1:-1]]
    for walker in walkers:
        walker.location = destination
    via = f", by {_and(passed)}" if passed else ""
    for walker in walkers:
        others = [w.name for w in walkers if w is not walker]
        company = f" with {_and(others)}" if others else ""
        text = f"I went from {origin} to {goal}{via}{company}."
        remember(sim, walker, "own_action", text, walker.id, seed_ids=seeds)
    who = _and([walker.name for walker in walkers])
    seen = [(start, f"{who} left for {goal}.")]
    seen += [(place, f"{who} passed by on the way to {goal}.") for place in path[1:-1]]
    seen += [(destination, f"{who} arrived from {origin}.")]
    for place, text in seen:
        saw = witness(sim, place, text, ids[0], ids, seed_ids=seeds)
        if place != destination:
            for npc_id in saw:
                for walker in ids:
                    sim.state.npcs[npc_id].last_seen[walker] = (
                        destination,
                        sim.tick,
                        True,
                    )
    for walker in walkers:
        start_activity(
            sim,
            walker,
            "go_to",
            1,
            task=f"just arrived from {origin}",
            destination=destination,
            companions=[w.id for w in walkers if w is not walker],
            seed_ids=seeds,
            intention_id=intention_id,
        )
        notice_tasks(sim, walker)
        queue_arrival(sim, walker, exclude=ids)


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"

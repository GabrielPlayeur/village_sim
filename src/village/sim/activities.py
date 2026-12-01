"""Start and finish durative activities, and let people notice tasks."""

from typing import Any

from village.models.activity import Activity, ActivityType
from village.sim.perception import remember, witness
from village.sim.simulation import Simulation
from village.world.state import NpcState


def start_activity(
    sim: Simulation,
    npc: NpcState,
    type: ActivityType,
    duration: int = 1,
    **details: Any,
) -> None:
    """Replace the NPC's activity. Tasks stop at nightfall.

    `details` are the other fields of Activity, such as the text of a task.
    """
    if type == "task":
        duration = min(duration, max(1, sim.clock.ticks_until_night(sim.tick)))
    npc.activity = Activity(
        type=type,
        location=npc.location,
        start_tick=sim.tick,
        duration=duration,
        **details,
    )
    _emit(sim, npc, "activity_started")
    if npc.activity.is_visible:
        witness(
            sim,
            npc.location,
            _seen_as(sim, npc),
            npc.id,
            (npc.id,),
            seed_ids=npc.activity.seed_ids,
        )


def notice_tasks(sim: Simulation, newcomer: NpcState) -> None:
    """Someone who arrives sees what the others are busy with."""
    for npc in sim.state.at(newcomer.location, (newcomer.id,)):
        if npc.activity is not None and npc.activity.is_visible:
            seeds = npc.activity.seed_ids
            text = _seen_as(sim, npc)
            remember(sim, newcomer, "observation", text, npc.id, seed_ids=seeds)


def abandon_task(sim: Simulation, npc: NpcState) -> None:
    """Remember a task that is dropped before its end."""
    if npc.activity is not None and npc.activity.is_visible:
        text = f"I left {npc.activity.label} unfinished."
        seeds = npc.activity.seed_ids
        remember(sim, npc, "own_action", text, npc.id, seed_ids=seeds)


def end_activity(sim: Simulation, npc: NpcState) -> None:
    """Clear the NPC's activity, so that it decides again."""
    if npc.activity is not None:
        _emit(sim, npc, "activity_ended")
        npc.activity = None


def finish_due_activities(sim: Simulation) -> None:
    """End every activity whose time is up."""
    for npc in sim.state.npcs.values():
        if npc.activity is not None and npc.activity.remaining(sim.tick) == 0:
            if npc.activity.is_visible:
                text = f"I finished {npc.activity.label}."
                seeds = npc.activity.seed_ids
                remember(sim, npc, "own_action", text, npc.id, seed_ids=seeds)
            end_activity(sim, npc)


def _seen_as(sim: Simulation, npc: NpcState) -> str:
    assert npc.activity is not None
    place = sim.state.location_name(npc.activity.location)
    return f"{npc.name} is {npc.activity.label} at {place}."


def _emit(sim: Simulation, npc: NpcState, event: Any) -> None:
    assert npc.activity is not None
    sim.events.emit(
        sim.tick,
        event,
        [npc.id],
        activity=npc.activity.model_dump(),
        time_of_day=sim.clock.time_of_day(sim.tick),
    )

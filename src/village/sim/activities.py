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
            (npc.id, *npc.activity.companions),
            seed_ids=npc.activity.seed_ids,
        )


def notice_tasks(sim: Simulation, newcomer: NpcState) -> None:
    """Someone who arrives sees what the others are busy with."""
    for npc in sim.state.at(newcomer.location, (newcomer.id,)):
        if npc.activity is not None and npc.activity.is_visible:
            seeds = npc.activity.seed_ids
            text = _seen_as(sim, npc)
            remember(sim, newcomer, "observation", text, npc.id, seed_ids=seeds)


def pause_task(sim: Simulation, npc: NpcState) -> None:
    """Put a task aside for a conversation: it goes on afterwards.

    The conversation takes the current tick, so one tick less is left. Nobody
    remembers a pause: the task is not abandoned.
    """
    task = npc.activity
    if task is None or task.type != "task":
        return
    left = task.remaining(sim.tick) - 1
    npc.paused = task.model_copy(update={"duration": left}) if left > 0 else None


def resume_task(sim: Simulation, npc: NpcState) -> None:
    """Go back to the task put aside, unless the night has come."""
    task, npc.paused = npc.paused, None
    if task is None or sim.clock.ticks_until_night(sim.tick) == 0:
        return
    start_activity(
        sim,
        npc,
        "task",
        task.duration,
        task=task.task,
        task_kind=task.task_kind,
        intention_id=task.intention_id,
        seed_ids=task.seed_ids,
        is_chosen=task.is_chosen,
    )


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
    """End every activity whose time is up. After a conversation, resume the task."""
    for npc in sim.state.npcs.values():
        if npc.activity is not None and npc.activity.remaining(sim.tick) == 0:
            if npc.activity.is_visible:
                text = f"I finished {npc.activity.label}."
                seeds = npc.activity.seed_ids
                remember(sim, npc, "own_action", text, npc.id, seed_ids=seeds)
            was_talking = npc.activity.type == "talk_to"
            end_activity(sim, npc)
            if was_talking:
                resume_task(sim, npc)


def count_the_day(sim: Simulation) -> None:
    """Called at the end of every waking tick: an hour of each task goes into the day."""
    for npc in sim.state.npcs.values():
        task = npc.activity
        if task is not None and task.type == "task" and task.task_kind is not None:
            hours = npc.today.hours
            hours[task.task_kind] = hours.get(task.task_kind, 0) + 1


def _seen_as(sim: Simulation, npc: NpcState) -> str:
    assert npc.activity is not None
    place = sim.state.location_name(npc.activity.location)
    company = [sim.state.npcs[other].name for other in npc.activity.companions]
    together = f" with {' and '.join(company)}" if company else ""
    return f"{npc.name} is {npc.activity.label}{together} at {place}."


def emit_activity(sim: Simulation, npc: NpcState, event: Any) -> None:
    """Log the start or the end of the NPC's current activity."""
    _emit(sim, npc, event)


def _emit(sim: Simulation, npc: NpcState, event: Any) -> None:
    assert npc.activity is not None
    sim.events.emit(
        sim.tick,
        event,
        [npc.id],
        activity=npc.activity.model_dump(),
        time_of_day=sim.clock.time_of_day(sim.tick),
    )

"""Start and finish durative activities."""

from village.models.activity import Activity, ActivityType
from village.sim.simulation import Simulation
from village.world.state import NpcState


def start_activity(
    sim: Simulation,
    npc: NpcState,
    type: ActivityType,
    duration: int = 1,
    intention_id: str | None = None,
) -> None:
    """Replace the NPC's activity. Work and rest stop at nightfall."""
    if type in ("work", "rest"):
        duration = min(duration, max(1, sim.clock.ticks_until_night(sim.tick)))
    npc.activity = Activity(
        type=type,
        location=npc.location,
        start_tick=sim.tick,
        duration=duration,
        intention_id=intention_id,
    )
    sim.events.emit(
        sim.tick, "activity_started", [npc.id], activity=npc.activity.model_dump()
    )


def end_activity(sim: Simulation, npc: NpcState) -> None:
    """Clear the NPC's activity, so that it decides again."""
    if npc.activity is not None:
        sim.events.emit(
            sim.tick, "activity_ended", [npc.id], activity=npc.activity.model_dump()
        )
        npc.activity = None


def finish_due_activities(sim: Simulation) -> None:
    """End every activity whose time is up."""
    for npc in sim.state.npcs.values():
        if npc.activity is not None and npc.activity.remaining(sim.tick) == 0:
            end_activity(sim, npc)

"""Decides who must make a `decide` call this tick, and why."""

import re

from village.models.activity import Trigger
from village.sim.simulation import Simulation
from village.world.state import NpcState


def queue_arrival(sim: Simulation, mover: NpcState) -> None:
    """Tell people at the mover's new location; `collect` filters at the next tick."""
    for npc in sim.state.at(mover.location, exclude=(mover.id,)):
        npc.pending_triggers.append(
            Trigger(type="arrival", detail=f"{mover.name} just arrived.", npc=mover.id)
        )


def collect(sim: Simulation) -> dict[str, list[Trigger]]:
    """Consume queued triggers. NPCs that are absent from the result keep going."""
    result = {}
    for npc in sim.state.npcs.values():
        triggers = [t for t in npc.pending_triggers if t.type != "arrival"]
        triggers += _gatherings(sim, npc)
        triggers += _plan_slots(sim, npc)
        triggers += _arrivals(sim, npc)
        npc.pending_triggers.clear()
        if npc.activity is None:
            triggers.append(Trigger(type="activity_ended", detail="You are free now."))
        if triggers:
            result[npc.id] = triggers
    return result


def is_relevant_arrival(sim: Simulation, npc: NpcState, mover_id: str) -> bool:
    """Only people the NPC cares about are worth an interruption."""
    if abs(npc.opinions[mover_id].affinity) >= sim.settings.arrival_min_affinity:
        return True
    if any(
        gathering.host == mover_id
        or (gathering.status == "ongoing" and gathering.location == npc.location)
        for gathering in sim.state.known_gatherings(npc.id)
    ):
        return True
    texts = [intention.text for intention in npc.active_intentions]
    slot = npc.plan_slot(sim.tick)
    if slot is not None:
        texts.append(slot.activity)
        if slot.with_npc == mover_id:
            return True
    return any(_mentions(text, sim.state.npcs[mover_id]) for text in texts)


def _mentions(text: str, npc: NpcState) -> bool:
    """Whole words only, so that "Tom" is not found in "tomorrow"."""
    names = "|".join(re.escape(name) for name in (npc.id, npc.name))
    return re.search(rf"\b({names})\b", text, re.IGNORECASE) is not None


def _gatherings(sim: Simulation, npc: NpcState) -> list[Trigger]:
    triggers = []
    for gathering in sim.state.known_gatherings(npc.id):
        start = sim.state.start_tick(gathering)
        warning = start - sim.settings.gathering_lead_ticks
        # Nobody is awake to be warned at night: warn at dawn instead.
        if sim.clock.is_night(warning):
            warning = start
        is_starting_here = sim.tick == start and npc.location == gathering.location
        if sim.tick == warning or is_starting_here:
            when = "starts now" if sim.tick == start else "is about to start"
            detail = f"A gathering {when} at {gathering.location}: {gathering.purpose}"
            triggers.append(
                Trigger(type="gathering", detail=detail, gathering_id=gathering.id)
            )
    return triggers


def _plan_slots(sim: Simulation, npc: NpcState) -> list[Trigger]:
    return [
        Trigger(
            type="plan_slot",
            detail=f"It is time for your plan: {slot.activity} at {slot.location}.",
        )
        for slot in npc.plan
        if slot.start_tick == sim.tick and slot.is_current(sim.tick)
    ]


def _arrivals(sim: Simulation, npc: NpcState) -> list[Trigger]:
    last = npc.last_arrival_trigger
    if last is not None and sim.tick - last < sim.settings.arrival_cooldown_ticks:
        return []
    arrivals = [
        trigger
        for trigger in npc.pending_triggers
        if trigger.type == "arrival"
        # They may have met and parted since: a stale arrival is not worth a call.
        and sim.state.npcs[trigger.npc].location == npc.location
        and is_relevant_arrival(sim, npc, trigger.npc)
    ]
    if arrivals:
        npc.last_arrival_trigger = sim.tick
    return arrivals

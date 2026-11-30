"""Gatherings: proposed by NPCs, spread by word of mouth, attended in person."""

from village.models.llm_io import Action
from village.models.provenance import Provenance
from village.models.social import Attendee, Gathering
from village.sim.perception import remember
from village.sim.simulation import Simulation
from village.world.state import NpcState

GATHERING_IMPORTANCE = 6  # just below an interruption: having a date is not urgent


def propose(
    sim: Simulation, npc: NpcState, action: Action, provenance: Provenance
) -> None:
    """Create a gathering. Only the host knows about it at first."""
    gathering = Gathering(
        id=f"gath_{len(sim.state.gatherings) + 1}",
        host=npc.id,
        purpose=action.purpose,
        location=action.location,
        day=sim.clock.day(sim.tick) + action.when_day,
        time_of_day=action.when_time,
        created_tick=sim.tick,
        host_intention_id=action.intention_id,
        seed_ids=provenance.seed_ids,
        exposed_seed_ids=provenance.exposed_seed_ids,
        known_by=[npc.id],
    )
    sim.state.gatherings[gathering.id] = gathering
    sim.events.emit(
        sim.tick, "gathering_proposed", [npc.id], gathering=gathering.model_dump()
    )
    place = sim.state.location_name(gathering.location)
    remember(
        sim,
        npc,
        "own_action",
        f"I decided to host a gathering at {place}, day {gathering.day} "
        f"{gathering.time_of_day}: {gathering.purpose}",
        npc.id,
        GATHERING_IMPORTANCE,
        seed_ids=gathering.seed_ids,
        gathering_id=gathering.id,
    )


def hear(
    sim: Simulation, gathering_id: str, listener: str, speaker: str, call_id: str
) -> bool:
    """The listener learns about a gathering. False if it already knew."""
    gathering = sim.state.gatherings[gathering_id]
    if listener in gathering.known_by:
        return False
    gathering.known_by.append(listener)
    sim.events.emit(
        sim.tick,
        "gathering_heard",
        [listener],
        gathering_id=gathering_id,
        learned_from=speaker,
        call_id=call_id,
    )
    return True


def open_and_close(sim: Simulation) -> None:
    """Close the windows that are over, then open the ones that start now."""
    for gathering in sim.state.gatherings.values():
        if gathering.status == "ongoing" and sim.tick >= _end_tick(sim, gathering):
            _close(sim, gathering)
        if gathering.status == "planned" and sim.tick >= sim.state.start_tick(
            gathering
        ):
            gathering.status = "ongoing"
            present = [npc.id for npc in sim.state.at(gathering.location)]
            sim.events.emit(
                sim.tick,
                "gathering_started",
                [gathering.host],
                gathering_id=gathering.id,
                present=present,
            )


def record_presence(sim: Simulation) -> None:
    """Count who is there at the end of the tick, once everybody has moved."""
    for gathering in sim.state.gatherings.values():
        if gathering.status != "ongoing":
            continue
        attendees = {attendee.npc: attendee for attendee in gathering.attendees}
        for npc in sim.state.at(gathering.location):
            if npc.id not in attendees:
                attendees[npc.id] = Attendee(npc=npc.id)
                gathering.attendees.append(attendees[npc.id])
            attendees[npc.id].ticks_present += 1


def _end_tick(sim: Simulation, gathering: Gathering) -> int:
    return sim.state.start_tick(gathering) + sim.clock.period_length


def _close(sim: Simulation, gathering: Gathering) -> None:
    gathering.status = "ended"
    for attendee in gathering.attendees:
        attendee.knew_about_it = attendee.npc in gathering.known_by
    present = [attendee.npc for attendee in gathering.attendees]
    sim.events.emit(
        sim.tick,
        "gathering_ended",
        present,
        gathering_id=gathering.id,
        attendees=[attendee.model_dump() for attendee in gathering.attendees],
        absent=[npc for npc in gathering.known_by if npc not in present],
    )
    npcs = sim.state.npcs
    for attendee in gathering.attendees:
        others = [npcs[npc].name for npc in present if npc != attendee.npc]
        company = f"with {', '.join(others)}" if others else "but nobody else came"
        remember(
            sim,
            npcs[attendee.npc],
            "observation",
            f"I was at the gathering of {npcs[gathering.host].name} "
            f"({gathering.purpose}), {company}.",
            attendee.npc,
            GATHERING_IMPORTANCE,
            seed_ids=gathering.seed_ids,
            gathering_id=gathering.id,
        )

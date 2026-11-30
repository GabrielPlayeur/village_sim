"""Apply the god interventions of a scenario. Each one is a seed."""

from village.agents.reflection import new_intention
from village.models.content import Give, Inspire, Intervention, Whisper, WorldEvent
from village.models.provenance import Provenance
from village.sim.perception import remember
from village.sim.simulation import Simulation
from village.world.state import WorldState

STRANGER = "a stranger"
GOD = "god"
WHISPER_IMPORTANCE = 9
EVENT_IMPORTANCE = 8
GIFT_IMPORTANCE = 7


def apply_interventions(sim: Simulation) -> None:
    """Apply everything scheduled for the current tick, in scenario order."""
    day = sim.clock.day(sim.tick)
    tick_of_day = sim.tick % sim.clock.ticks_per_day
    for intervention in sim.config.scenario.interventions:
        if (intervention.day, intervention.tick_of_day) == (day, tick_of_day):
            _apply(sim, intervention)


def _apply(sim: Simulation, intervention: Intervention) -> None:
    match intervention:
        case Whisper():
            _whisper(sim, intervention)
        case Inspire():
            _inspire(sim, intervention)
        case WorldEvent():
            _event(sim, intervention)
        case Give():
            _give(sim, intervention)


def _whisper(sim: Simulation, whisper: Whisper) -> None:
    seed, target = whisper.seed_id, sim.state.npcs[whisper.target]
    rumor = sim.state.rumors.create(seed, whisper.message, target.id, sim.tick)
    sim.events.emit(
        sim.tick,
        "god_whisper",
        [target.id],
        seed_id=seed,
        rumor_id=rumor.id,
        message=whisper.message,
    )
    version = sim.state.rumors.learn(
        rumor.id, target.id, whisper.message, STRANGER, sim.tick
    )
    sim.events.emit(
        sim.tick, "rumor_learned", [target.id], version=version.model_dump()
    )
    remember(
        sim,
        target,
        "rumor",
        f"A stranger whispered to me: {whisper.message}",
        STRANGER,
        WHISPER_IMPORTANCE,
        seed_ids=[seed],
        rumor_id=rumor.id,
    )


def _inspire(sim: Simulation, inspire: Inspire) -> None:
    seed, target = inspire.seed_id, sim.state.npcs[inspire.target]
    memory = remember(
        sim,
        target,
        "desire",
        f"An inner desire: {inspire.desire}",
        GOD,
        seed_ids=[seed],
    )
    # There is no intention before the first night. Without this one, an inspired
    # action of day 1 could not be traced to its seed.
    intention = new_intention(
        target,
        inspire.desire,
        sim.clock.day(sim.tick),
        Provenance(seed_ids=[seed]),
        origin="inspired",
    )
    intention.because_memory_ids = [memory.id]
    sim.events.emit(
        sim.tick,
        "god_inspire",
        [target.id],
        seed_id=seed,
        desire=inspire.desire,
        intention=intention.model_dump(),
    )


def _event(sim: Simulation, event: WorldEvent) -> None:
    for item in event.remove_items + event.add_items:
        _take_away(sim.state, item)
    for item in event.add_items:
        sim.state.location_items[event.location].append(item)
    witnesses = [
        npc
        for npc in sim.state.npcs.values()
        if event.location is None
        or npc.id in event.witnesses
        or (npc.location == event.location and not npc.is_asleep)
    ]
    sim.events.emit(
        sim.tick,
        "god_event",
        [npc.id for npc in witnesses],
        seed_id=event.seed_id,
        location=event.location,
        description=event.description,
        add_items=event.add_items,
        remove_items=event.remove_items,
    )
    for npc in witnesses:
        remember(
            sim,
            npc,
            "observation",
            event.description,
            GOD,
            EVENT_IMPORTANCE,
            seed_ids=[event.seed_id],
        )


def _give(sim: Simulation, give: Give) -> None:
    target = sim.state.npcs[give.target]
    _take_away(sim.state, give.item)
    target.inventory.append(give.item)
    sim.events.emit(
        sim.tick, "god_give", [target.id], seed_id=give.seed_id, item=give.item
    )
    remember(
        sim,
        target,
        "observation",
        f"I found {sim.state.item_name(give.item)} among my things.",
        GOD,
        GIFT_IMPORTANCE,
        seed_ids=[give.seed_id],
    )


def _take_away(state: WorldState, item: str) -> None:
    """An item exists in one place at most: remove it wherever it is."""
    for holder in [npc.inventory for npc in state.npcs.values()]:
        if item in holder:
            holder.remove(item)
    for items in state.location_items.values():
        if item in items:
            items.remove(item)

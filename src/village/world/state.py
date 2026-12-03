"""Mutable state of a running simulation."""

import re
from dataclasses import dataclass, field

from village.agents.memory import MemoryStore
from village.agents.retrieval import RelevanceFn, keyword_overlap
from village.models.activity import Activity, Agreement, DaySoFar, Trigger
from village.models.content import Location, ResolvedConfig, World
from village.models.records import Snapshot
from village.models.social import Intention, Opinion, PlanSlot
from village.models.village import Character, Resident, Role
from village.world.clock import Clock
from village.world.graph import LocationGraph


@dataclass
class NpcState:
    """Everything that changes about one NPC."""

    card: Character
    role: Role
    home: str  # where it sleeps
    location: str
    opinions: dict[str, Opinion]
    memories: MemoryStore = field(default_factory=MemoryStore)
    intentions: list[Intention] = field(default_factory=list)  # inactive ones too
    plan: list[PlanSlot] = field(default_factory=list)
    last_reflection: int = -1  # tick
    activity: Activity | None = None
    paused: Activity | None = None  # a task put aside for a conversation, to resume
    today: DaySoFar = field(default_factory=DaySoFar)  # reset every morning
    pending_triggers: list[Trigger] = field(default_factory=list)
    last_arrival_trigger: int | None = None  # tick, for the cooldown
    # A joint action agreed in a conversation, carried out at the next tick without a call.
    agreement: Agreement | None = None
    # Where the NPC last saw each other one: (place, tick, seen leaving for that place).
    last_seen: dict[str, tuple[str, int, bool]] = field(default_factory=dict)

    @property
    def id(self) -> str:
        """Shortcut to the card id."""
        return self.card.id

    @property
    def name(self) -> str:
        """Shortcut to the display name."""
        return self.card.name

    def is_named_in(self, text: str) -> bool:
        """Whole words only, so that "Tom" is not found in "tomorrow"."""
        names = "|".join(re.escape(name) for name in (self.id, self.name))
        return re.search(rf"\b({names})\b", text, re.IGNORECASE) is not None

    @property
    def active_intentions(self) -> list[Intention]:
        """What the NPC currently means to do."""
        return [intention for intention in self.intentions if intention.active]

    def plan_slot(self, tick: int) -> PlanSlot | None:
        """The slot of the plan that is running now."""
        return next((slot for slot in self.plan if slot.is_current(tick)), None)

    @property
    def is_asleep(self) -> bool:
        """Sleeping NPCs perceive nothing."""
        return self.activity is not None and self.activity.type == "sleep"


@dataclass
class WorldState:
    """The whole village at the current tick."""

    world: World
    graph: LocationGraph
    clock: Clock
    npcs: dict[str, NpcState]
    tick: int = 0
    situation: str = ""  # what everybody knows
    relevance: RelevanceFn = keyword_overlap  # how memories are matched to a moment
    # Who talks with whom this tick (or to "everyone"): set by the decide step, read by
    # later decisions.
    talking: dict[str, str] = field(default_factory=dict)
    # What close looks found, by thing (see sim/examining.py): true from then on.
    findings: dict[str, str] = field(default_factory=dict)

    def at(self, location: str, exclude: tuple[str, ...] = ()) -> list[NpcState]:
        """NPCs at a location, in cast order."""
        return [
            npc
            for npc in self.npcs.values()
            if npc.location == location and npc.id not in exclude
        ]

    def talking_label(self, npc_id: str) -> str | None:
        """What someone in a conversation this tick is seen doing, else None."""
        partner = self.talking.get(npc_id)
        if partner is None:
            return None
        if partner not in self.npcs:  # "everyone": a line said aloud to all here
            return "speaking to everyone here"
        return f"talking with {self.npcs[partner].name}"

    def location_name(self, location: str) -> str:
        """Display name of a location."""
        return next(loc.name for loc in self.world.locations if loc.id == location)


def initial_state(
    config: ResolvedConfig, relevance: RelevanceFn = keyword_overlap
) -> WorldState:
    """Build the state at tick 0."""
    roles = {slot: role for role in config.roles for slot in role.slots}
    npcs = {
        card.id: _initial_npc(card, resident, roles[resident.slot], config)
        for card, resident in zip(config.characters, config.village.residents)
    }
    return WorldState(
        world=config.world,
        graph=LocationGraph(config.world),
        clock=Clock(config.scenario.settings.ticks_per_day),
        npcs=npcs,
        situation=situation_at(config, list(npcs.values()), -1),
        relevance=relevance,
    )


def situation_at(config: ResolvedConfig, npcs: list[NpcState], tick: int) -> str:
    """What everybody knows at a tick: the situation, the news of the schedule so far
    ("Day 3, evening: the festival has begun."), then who and what the village is."""
    clock = Clock(config.scenario.settings.ticks_per_day)
    news = [
        f"Day {beat.day}, {clock.time_of_day(at)}: {beat.news}"
        for beat in config.scenario.schedule
        if (at := clock.tick_at(beat.day, beat.hour)) <= tick
    ]
    situation = " ".join([config.scenario.situation, *news])
    return _with_roster(situation, npcs, config.world.locations)


def _with_roster(situation: str, npcs: list[NpcState], places: list[Location]) -> str:
    """The village is closed and everybody knows everybody and every place: a made-up
    name (Tom's "old Wick", his "mill ford") can then be called a lie, instead of being
    looked for during days, and the narrator does not make it real. Nights are slept
    through by the engine, so nobody plans a night watch that cannot happen."""
    names = ", ".join(f"{npc.name} ({npc.role.name})" for npc in npcs)
    spots = [place.name for place in places if not place.is_house]
    where = ", ".join([*spots, "the villagers' houses"])
    roster = (
        f"The villagers are {names}. Nobody else lives in the village. "
        f"The places are {where}; there is no other place. "
        "At night everyone sleeps at home."
    )
    return f"{situation} {roster}".strip()


def restored_state(
    config: ResolvedConfig, saved: Snapshot, relevance: RelevanceFn = keyword_overlap
) -> WorldState:
    """What a snapshot says about people. Triggers are not restored."""
    state = initial_state(config, relevance)
    state.tick = saved.tick
    state.situation = situation_at(config, list(state.npcs.values()), saved.tick)
    for npc_id, kept in saved.npcs.items():
        npc = state.npcs[npc_id]
        npc.location, npc.activity = kept.location, kept.activity
        npc.memories = MemoryStore.of(kept.memories)
        npc.opinions, npc.intentions = kept.opinions, kept.intentions
        npc.plan = kept.plan
    return state


def _initial_npc(
    card: Character, resident: Resident, role: Role, config: ResolvedConfig
) -> NpcState:
    home = resident.house or role.workplace
    assert home is not None  # checked when the config was loaded
    opinions = {
        other.id: Opinion(affinity=0, note="No particular opinion.")
        for other in config.characters
        if other.id != card.id
    }
    for npc, rel in config.village.relationships.get(card.id, {}).items():
        opinions[npc] = Opinion(affinity=rel.affinity, note=rel.note)
    return NpcState(card=card, role=role, home=home, location=home, opinions=opinions)

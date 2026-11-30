"""Mutable state of a running simulation."""

from dataclasses import dataclass, field

from village.agents.memory import MemoryStore
from village.models.activity import Activity, Trigger
from village.models.content import Character, ResolvedConfig, World
from village.models.social import Intention, Opinion, PlanSlot


@dataclass
class NpcState:
    """Everything that changes about one NPC."""

    card: Character
    location: str
    inventory: list[str]
    opinions: dict[str, Opinion]
    memories: MemoryStore = field(default_factory=MemoryStore)
    intentions: list[Intention] = field(default_factory=list)  # inactive ones too
    plan: list[PlanSlot] = field(default_factory=list)
    reflected_count: int = 0  # how many memories were already reflected upon
    activity: Activity | None = None
    pending_triggers: list[Trigger] = field(default_factory=list)
    last_arrival_trigger: int | None = None  # tick, for the cooldown

    @property
    def id(self) -> str:
        """Shortcut to the card id."""
        return self.card.id

    @property
    def name(self) -> str:
        """Shortcut to the display name."""
        return self.card.name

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
    """Positions, inventories and activities of the whole village."""

    world: World
    npcs: dict[str, NpcState]
    location_items: dict[str, list[str]]

    def at(self, location: str, exclude: tuple[str, ...] = ()) -> list[NpcState]:
        """NPCs at a location, in cast order."""
        return [
            npc
            for npc in self.npcs.values()
            if npc.location == location and npc.id not in exclude
        ]

    def location_name(self, location: str) -> str:
        """Display name of a location."""
        return next(loc.name for loc in self.world.locations if loc.id == location)

    def item_name(self, item: str) -> str:
        """Display name of an item."""
        return next(it.name for it in self.world.items if it.id == item)


def initial_state(config: ResolvedConfig) -> WorldState:
    """Build the state at tick 0."""
    npcs = {card.id: _initial_npc(card, config) for card in config.characters}
    location_items: dict[str, list[str]] = {
        loc.id: [] for loc in config.world.locations
    }
    for item in config.world.items:
        if item.location is not None:
            location_items[item.location].append(item.id)
    return WorldState(config.world, npcs, location_items)


def _initial_npc(card: Character, config: ResolvedConfig) -> NpcState:
    opinions = {
        other.id: Opinion(affinity=0, note="No particular opinion.")
        for other in config.characters
        if other.id != card.id
    }
    for npc, rel in card.relationships.items():
        opinions[npc] = Opinion(affinity=rel.affinity, note=rel.note)
    return NpcState(
        card=card,
        location=card.start_location,
        inventory=list(card.inventory),
        opinions=opinions,
    )

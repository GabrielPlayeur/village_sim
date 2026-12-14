"""Resolve an event file into the configuration of one run."""

from pathlib import Path

from village.library import Library, load_library, read_yaml, require, unique
from village.models.content import ResolvedConfig, Scenario
from village.models.event import EventFile, todos
from village.models.village import Resident, Village
from village.world.graph import LocationGraph


def load_event(path: Path) -> EventFile:
    """Read an event file, without checking it against the library."""
    return EventFile.model_validate(read_yaml(path))


def load_config(
    event_path: Path, config_dir: Path | None = None, allow_draft: bool = False
) -> ResolvedConfig:
    """Load an event with the shared content of the config folder.

    Without config_dir, the config folder is the first parent of the event that holds a
    world.yaml, or a config/ folder that does. A draft still contains TODO fields: it is
    refused unless allow_draft (mock runs only make sense with it).
    """
    root = config_dir or find_config_dir(event_path)
    library = load_library(root)
    event = load_event(event_path)
    left = todos(event)
    if left and not allow_draft:
        raise ValueError(
            f"{event_path} is a draft: {len(left)} TODO left, first {left[:3]}. "
            "See docs/engine_overview.html"
        )
    check_event(event, library)
    village = Village(
        seed=event.seed,
        split=event.split,
        residents=[
            Resident(slot=c.slot, character=c.id, house=c.house)
            for c in event.characters
        ],
        relationships=event.relationships,
    )
    config = ResolvedConfig(
        world=library.world,
        roles=library.roles,
        village=village,
        characters=[character.card() for character in event.characters],
        scenario=Scenario(
            name=event.id,
            lore=event.lore,
            seed=event.seed,
            days=event.days,
            situation=event.situation,
            facts=event.facts,
            schedule=event.schedule,
            settings=event.settings,
        ),
    )
    _name_houses(config)
    check_config(config)
    return config


def find_config_dir(path: Path) -> Path:
    """The config folder an event belongs to."""
    for folder in path.resolve().parents:
        for candidate in (folder, folder / "config"):
            if (candidate / "world.yaml").exists():
                return candidate
    raise ValueError(f"no config folder (with a world.yaml) above {path}")


def check_config(config: ResolvedConfig) -> None:
    """Raise ValueError when the world and the facts do not match up."""
    locations = unique("location", [loc.id for loc in config.world.locations])
    for edge in config.world.edges:
        require(f"edge {edge}", edge, locations)
        if config.world.center not in edge:
            raise ValueError(f"edge {edge} does not touch {config.world.center}")
    LocationGraph(config.world).check_connected()

    cast = {card.id for card in config.characters}
    for fact in config.scenario.facts:
        require(f"fact {fact.seed_id}", fact.known_by, cast)


def check_event(event: EventFile, library: Library) -> None:
    """Raise ValueError when the event does not fit the roles, the world or its split."""
    slots = library.slots
    filled = unique("slot", [c.slot for c in event.characters])
    require("slots of the event", filled, slots)
    require("event (nobody for slots)", slots, filled)
    cast = unique("character", [c.id for c in event.characters])
    unique("character name", [c.name for c in event.characters])
    houses = {loc.id for loc in library.world.locations if loc.is_house}
    for character in event.characters:
        role = slots[character.slot]
        if character.role != role.id:
            raise ValueError(
                f"slot {character.slot}: {character.id} is a {character.role}"
            )
        require(f"traits of {character.id}", character.traits, library.traits)
        if role.sleeps_at == "own_house":
            require(f"house of {character.id}", [character.house], houses)
        elif character.house is not None:
            raise ValueError(f"slot {character.slot} sleeps at the workplace")
    unique("house", [c.house for c in event.characters if c.house is not None])
    require("relationships", event.relationships, cast)
    for who, row in event.relationships.items():
        require(f"relationships of {who}", row, cast - {who})
    for fact in event.facts:
        require("fact", fact.known_by, cast)
    if event.split == "train" and event.lore in library.splits.held_out_lores:
        raise ValueError(
            f"lore {event.lore} is held out: use an event of the test split"
        )


def _name_houses(config: ResolvedConfig) -> None:
    owners = {
        resident.house: card.name
        for resident, card in zip(config.village.residents, config.characters)
    }
    for location in config.world.locations:
        if location.id in owners:
            location.name = f"{owners[location.id]}'s house"

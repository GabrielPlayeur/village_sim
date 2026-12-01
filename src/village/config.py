"""Resolve a scenario and a village into the configuration of one run."""

from pathlib import Path

from village.library import Library, load_library, read_yaml, require, unique
from village.models.content import ResolvedConfig, Scenario, WorldEvent
from village.models.village import Role, Village
from village.world.graph import LocationGraph


def load_config(
    scenario_path: Path,
    village_path: Path | None = None,
    config_dir: Path | None = None,
) -> ResolvedConfig:
    """Load a scenario with a village, by default the one named in the scenario.

    Without config_dir, the rest of the content is looked up next to the scenarios.
    """
    root = config_dir or scenario_path.resolve().parent.parent
    library = load_library(root)
    scenario = Scenario.model_validate(read_yaml(scenario_path))
    if village_path is None:
        if scenario.village is None:
            raise ValueError(f"scenario {scenario.name} needs a village file")
        village_path = root / scenario.village
    village = Village.model_validate(read_yaml(village_path))
    _check_village(village, library)
    _check_split(scenario, village, library)
    config = ResolvedConfig(
        world=library.world,
        roles=library.roles,
        village=village,
        characters=[library.pool[r.character] for r in village.residents],
        scenario=scenario,
    )
    _name_houses(config)
    _resolve_slots(config)
    check_config(config)
    return config


def check_config(config: ResolvedConfig) -> None:
    """Raise ValueError when the world and the interventions do not match up."""
    locations = unique("location", [loc.id for loc in config.world.locations])
    for edge in config.world.edges:
        require(f"edge {edge}", edge, locations)
        if config.world.center not in edge:
            raise ValueError(f"edge {edge} does not touch {config.world.center}")
    LocationGraph(config.world).check_connected()

    ticks_per_day = config.scenario.settings.ticks_per_day
    cast = {card.id for card in config.characters}
    for intervention in config.scenario.interventions:
        label = f"intervention {intervention.seed_id}"
        if isinstance(intervention, WorldEvent):
            require(label, intervention.witnesses, cast)
            if intervention.location is not None:
                require(label, [intervention.location], locations)
        else:
            require(label, [intervention.target], cast)
        if intervention.tick_of_day >= ticks_per_day:
            raise ValueError(f"{label}: tick_of_day is out of range")


def _check_village(village: Village, library: Library) -> None:
    slots = library.slots
    filled = unique("slot", [r.slot for r in village.residents])
    require("slots of the village", filled, slots)
    require("village (no resident for slots)", slots, filled)
    cast = unique("resident", [r.character for r in village.residents])
    require("residents", cast, library.pool)
    for resident in village.residents:
        _check_resident(resident.slot, slots[resident.slot], village, library)
    unique("house", [r.house for r in village.residents if r.house is not None])
    require("relationships", village.relationships, cast)
    for who, row in village.relationships.items():
        require(f"relationships of {who}", row, cast - {who})


def _check_resident(slot: str, role: Role, village: Village, library: Library) -> None:
    resident = next(r for r in village.residents if r.slot == slot)
    card = library.pool[resident.character]
    if card.role != role.id:
        raise ValueError(f"slot {slot}: {card.id} is a {card.role}")
    if role.sleeps_at == "own_house":
        houses = {loc.id for loc in library.world.locations if loc.is_house}
        require(f"house of {card.id}", [resident.house], houses)
    elif resident.house is not None:
        raise ValueError(f"slot {slot} sleeps at the workplace and has no house")


def _check_split(scenario: Scenario, village: Village, library: Library) -> None:
    """Keep test content out of training runs."""
    if village.split == "test":
        return
    splits = library.splits
    if scenario.name in splits.held_out_scenarios:
        raise ValueError(
            f"{scenario.name} is held out: use a village of the test split"
        )
    held_out = [
        r.character
        for r in village.residents
        if r.character in splits.held_out_characters
    ]
    if held_out:
        raise ValueError(f"held-out characters in a training village: {held_out}")


def _name_houses(config: ResolvedConfig) -> None:
    owners = {
        resident.house: card.name
        for resident, card in zip(config.village.residents, config.characters)
    }
    for location in config.world.locations:
        if location.id in owners:
            location.name = f"{owners[location.id]}'s house"


def _resolve_slots(config: ResolvedConfig) -> None:
    """Replace slots by the people who fill them in this village."""
    people = {r.slot: r.character for r in config.village.residents}
    names = {
        resident.slot: card.name
        for resident, card in zip(config.village.residents, config.characters)
    }
    for item in config.scenario.interventions:
        label = f"intervention {item.seed_id}"
        for field in ("message", "desire", "description"):
            if hasattr(item, field):
                try:
                    text = getattr(item, field).format_map(names)
                except KeyError as error:
                    raise ValueError(f"{label}: unknown slot {error}") from error
                setattr(item, field, text)
        if isinstance(item, WorldEvent):
            require(label, item.witnesses, people)
            item.witnesses = [people[slot] for slot in item.witnesses]
        else:
            require(label, [item.target], people)
            item.target = people[item.target]

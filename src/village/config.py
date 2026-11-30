"""Load the YAML files and check that they refer to things that exist."""

from pathlib import Path
from typing import Any

import yaml

from village.models.content import Character, ResolvedConfig, Scenario, World
from village.world.graph import LocationGraph


def load_config(scenario_path: Path, config_dir: Path | None = None) -> ResolvedConfig:
    """Load a scenario with its world and cast.

    By default the world and cards are looked up next to the scenarios folder.
    """
    root = config_dir or scenario_path.resolve().parent.parent
    scenario = Scenario.model_validate(_read_yaml(scenario_path))
    world = World.model_validate(_read_yaml(root / "world.yaml"))
    cards = [
        Character.model_validate(_read_yaml(path))
        for path in sorted((root / "characters").glob("*.yaml"))
    ]
    by_id = {card.id: card for card in cards}
    unknown = [npc for npc in scenario.cast if npc not in by_id]
    if unknown:
        raise ValueError(f"cast members without a card: {unknown}")
    cast = [by_id[npc] for npc in scenario.cast]
    # People outside the cast do not exist in this run, so nobody knows them.
    for card in cast:
        card.relationships = {
            npc: rel for npc, rel in card.relationships.items() if npc in scenario.cast
        }
    config = ResolvedConfig(world=world, characters=cast, scenario=scenario)
    check_config(config)
    return config


def check_config(config: ResolvedConfig) -> None:
    """Raise ValueError when ids do not match up."""
    locations = _unique("location", [loc.id for loc in config.world.locations])
    items = _unique("item", [item.id for item in config.world.items])
    _unique("character", [card.id for card in config.characters])
    for edge in config.world.edges:
        _require(f"edge {edge}", edge, locations)
    LocationGraph(config.world).check_connected()

    owned = [item for card in config.characters for item in card.inventory]
    _unique("owned item", owned)
    for card in config.characters:
        places = (card.home, card.workplace, card.start_location)
        _require(f"places of {card.id}", places, locations)
        _require(f"inventory of {card.id}", card.inventory, items)
    for item in config.world.items:
        if item.location is not None:
            _require(f"location of {item.id}", [item.location], locations)
            if item.id in owned:
                raise ValueError(f"item {item.id} is both owned and lying somewhere")


def _read_yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _unique(label: str, ids: list[str]) -> set[str]:
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate {label} id in {ids}")
    return set(ids)


def _require(label: str, ids: Any, known: set[str]) -> None:
    unknown = [item for item in ids if item not in known]
    if unknown:
        raise ValueError(f"{label}: unknown ids {unknown}")

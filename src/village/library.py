"""Loads the content that all villages share: roles, traits and characters."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from village.models.content import World
from village.models.village import Character, Role, Splits


@dataclass
class Library:
    """Everything in the config folder except scenarios and villages."""

    world: World
    roles: list[Role]
    traits: list[str]
    pool: dict[str, Character]
    splits: Splits

    @property
    def slots(self) -> dict[str, Role]:
        """Every slot of a village, in order."""
        return {slot: role for role in self.roles for slot in role.slots}


def read_yaml(path: Path) -> Any:
    """Content of a YAML file."""
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def require(label: str, ids: Any, known: Any) -> None:
    """Raise ValueError if some ids are unknown."""
    unknown = [item for item in ids if item not in known]
    if unknown:
        raise ValueError(f"{label}: unknown ids {unknown}")


def unique(label: str, ids: list[str]) -> set[str]:
    """The ids as a set. Raise ValueError if one appears twice."""
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate {label} id in {ids}")
    return set(ids)


def load_library(root: Path) -> Library:
    """Load and check the config folder."""
    pool = [
        Character.model_validate(read_yaml(path))
        for path in sorted((root / "characters" / "pool").glob("*.yaml"))
    ]
    unique("character", [card.id for card in pool])
    unique("character name", [card.name for card in pool])
    library = Library(
        world=World.model_validate(read_yaml(root / "world.yaml")),
        roles=[Role.model_validate(role) for role in read_yaml(root / "roles.yaml")],
        traits=read_yaml(root / "traits.yaml"),
        pool={card.id: card for card in pool},
        splits=Splits.model_validate(read_yaml(root / "splits.yaml")),
    )
    check_library(library)
    return library


def check_library(library: Library) -> None:
    """Raise ValueError when ids do not match up."""
    locations = {loc.id for loc in library.world.locations}
    roles = unique("role", [role.id for role in library.roles])
    traits = unique("trait", library.traits)
    for role in library.roles:
        if role.workplace is not None:
            require(f"workplace of {role.id}", [role.workplace], locations)
        elif role.sleeps_at == "workplace":
            raise ValueError(f"role {role.id} sleeps at a workplace but has none")
    for card in library.pool.values():
        require(f"role of {card.id}", [card.role], roles)
        require(f"traits of {card.id}", card.traits, traits)
    require("held-out characters", library.splits.held_out_characters, library.pool)

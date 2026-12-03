"""Loads the content that all events share: world, roles, traits, rules and lores."""

import string
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from village.models.content import World
from village.models.event import GenerationOptions, Lore
from village.models.rules import RelationshipRules
from village.models.village import Role, Splits


@dataclass
class Library:
    """Everything in the config folder except the events."""

    world: World
    roles: list[Role]
    traits: list[str]
    splits: Splits
    rules: RelationshipRules
    generation: GenerationOptions
    lores: list[Lore]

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
    library = Library(
        world=World.model_validate(read_yaml(root / "world.yaml")),
        roles=[Role.model_validate(role) for role in read_yaml(root / "roles.yaml")],
        traits=read_yaml(root / "traits.yaml"),
        splits=Splits.model_validate(read_yaml(root / "splits.yaml")),
        rules=RelationshipRules.model_validate(
            read_yaml(root / "relationship_rules.yaml")
        ),
        generation=GenerationOptions.model_validate(
            read_yaml(root / "generation.yaml")
        ),
        lores=[Lore.model_validate(lore) for lore in read_yaml(root / "lores.yaml")],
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
    rules = library.rules
    for rule in rules.traits:
        require("trait rule", [rule.who, rule.toward], traits)
    for pair in rules.strong_pairs:
        require("strong pair", pair, roles)
    require("role rules", [rule.role for rule in rules.roles], roles)
    _check_generation(library, roles, traits)
    lores = unique("lore", [lore.id for lore in library.lores])
    require("held-out lores", library.splits.held_out_lores, lores)
    for lore in library.lores:
        _check_lore(lore, set(library.slots))


def _check_generation(library: Library, roles: set[str], traits: set[str]) -> None:
    options = library.generation
    require("roles of generation.yaml", roles, options.roles)
    require("roles of generation.yaml", options.roles, roles)
    for pair in options.incompatible_traits:
        require("incompatible traits", pair, traits)
    require("role traits", options.role_traits, traits)
    for trait, allowed in options.role_traits.items():
        require(f"roles of trait {trait}", allowed, roles)
    slots = len(library.slots)
    houses = sum(loc.is_house for loc in library.world.locations)
    own_house = sum(r.count for r in library.roles if r.sleeps_at == "own_house")
    if own_house > houses:
        raise ValueError(f"{own_house} people need a house but there are {houses}")
    if len(options.last_names) < slots:
        raise ValueError(f"generation.yaml needs at least {slots} last names")
    if len({name.lower() for name in options.first_names}) < slots:
        raise ValueError(f"generation.yaml needs at least {slots} first names")


def _check_lore(lore: Lore, slots: set[str]) -> None:
    label = f"lore {lore.id}"
    texts = [lore.situation, lore.brief, *[f.text for f in lore.facts]]
    texts += [beat.news for beat in lore.schedule]
    used = {
        field
        for text in texts
        for _, field, _, _ in string.Formatter().parse(text)
        if field
    }
    require(label, used, slots)
    require(f"{label} secrets", lore.secrets, slots)
    for fact in lore.facts:
        require(f"{label} facts", fact.known_by, slots)

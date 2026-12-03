"""Draw random characters for every slot (after Esteban's generator)."""

import random
import re

from village.library import Library
from village.models.event import TODO, EventCharacter, Lore


def draw_characters(library: Library, seed: int, lore: Lore) -> list[EventCharacter]:
    """One new character per slot. What only a writer can invent is left TODO."""
    rng = random.Random(f"{seed}|characters")
    options = library.generation
    slots = library.slots
    first_names = rng.sample(_distinct_first_names(options.first_names), len(slots))
    last_names = rng.sample(options.last_names, len(slots))
    # Without replacement: no two people of a village talk the same particular way.
    quirks = rng.sample(options.speech_quirks, len(slots))
    houses = [loc.id for loc in library.world.locations if loc.is_house]
    characters = []
    for (slot, role), first, last, quirk in zip(
        slots.items(), first_names, last_names, quirks, strict=True
    ):
        house = houses.pop(0) if role.sleeps_at == "own_house" else None
        generation = options.roles[role.id]
        # Always draw, so that the same seed gives the same cast with any lore.
        has_secret = rng.random() < options.secret_probability or slot in lore.secrets
        has_quirk = rng.random() < options.speech_quirk_probability
        characters.append(
            EventCharacter(
                id=slug(first),
                name=f"{first} {last}",
                age=rng.randint(*generation.ages),
                role=role.id,
                sociability=rng.choices(
                    options.sociability.levels, options.sociability.weights
                )[0],
                traits=draw_traits(library, rng, role.id),
                speech_style=quirk if has_quirk else "",
                goals=[TODO],
                secret=TODO if has_secret else None,
                backstory=TODO,
                routine=TODO,
                knowledge_limits=generation.knowledge_limits,
                slot=slot,
                house=house,
            )
        )
    return characters


def draw_traits(library: Library, rng: random.Random, role: str) -> list[str]:
    """Two or three traits that fit the role and do not contradict each other."""
    options = library.generation
    low, high = options.traits_per_character
    clashes = {frozenset(pair) for pair in options.incompatible_traits}
    count = rng.randint(low, high)
    traits: list[str] = []
    for trait in rng.sample(library.traits, len(library.traits)):
        if role not in options.role_traits.get(trait, [role]):
            continue
        if not any(frozenset((trait, kept)) in clashes for kept in traits):
            traits.append(trait)
        if len(traits) == count:
            return traits
    raise ValueError("traits.yaml has too few compatible traits")


def slug(name: str) -> str:
    """An id for a name: lower case letters, digits and underscores."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _distinct_first_names(names: list[str]) -> list[str]:
    """Ids come from first names, so two names with the same id cannot meet."""
    seen: dict[str, str] = {}
    for name in names:
        seen.setdefault(slug(name), name)
    return list(seen.values())

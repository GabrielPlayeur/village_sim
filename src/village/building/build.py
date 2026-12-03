"""Build a whole event: a lore, eight new characters and their relationships."""

import random
from typing import Any

from village.building.characters import draw_characters
from village.building.relationships import build_relationships
from village.library import Library
from village.models.content import Fact
from village.models.event import TODO, EventCharacter, EventFile, Lore
from village.models.village import Split


def build_event(
    library: Library, seed: int, split: Split = "train", lore_id: str | None = None
) -> EventFile:
    """Same library, seed, split and lore: same event."""
    lore = pick_lore(library, seed, split, lore_id)
    characters = draw_characters(library, seed, lore)
    cards = [character.card() for character in characters]
    return EventFile(
        id=f"{lore.id}_{seed}",
        seed=seed,
        split=split,
        lore=lore.id,
        characters=characters,
        relationships=build_relationships(cards, library.rules, seed),
        **_story(lore, characters),
    )


def twin_event(library: Library, source: EventFile, lore_id: str) -> EventFile:
    """The same people and relationships in another lore, to compare two stories.

    Who they are stays (backstories, traits, speech, secrets, notes). What they want
    for the coming days depends on the situation: goals become TODO again, and so does
    the secret of anyone the new lore needs one from.
    """
    lore = pick_lore(library, source.seed, source.split, lore_id)
    if lore.id == source.lore:
        raise ValueError(f"{source.id} already uses the lore {lore.id}")
    characters = []
    for character in source.characters:
        changes: dict[str, Any] = {"goals": [TODO]}
        if character.slot in lore.secrets:
            changes["secret"] = TODO
        characters.append(character.model_copy(update=changes, deep=True))
    return source.model_copy(
        update={
            "id": f"{lore.id}_{source.seed}_twin",
            "lore": lore.id,
            "characters": characters,
            "written_by": None,
            "twin_of": source.id,
            **_story(lore, characters),
        },
        deep=True,
    )


def _story(lore: Lore, characters: list[EventCharacter]) -> dict[str, Any]:
    """The lore with names and ids instead of slots."""
    names = {c.slot: c.name for c in characters}
    ids = {c.slot: c.id for c in characters}
    label = f"lore {lore.id}"
    return {
        "days": lore.days,
        "brief": with_names(label, lore.brief, names),
        "situation": with_names(label, lore.situation, names),
        "facts": [
            Fact(
                text=with_names(label, fact.text, names),
                known_by=[ids[slot] for slot in fact.known_by],
            )
            for fact in lore.facts
        ],
        "schedule": [
            beat.model_copy(update={"news": with_names(label, beat.news, names)})
            for beat in lore.schedule
        ],
    }


def pick_lore(library: Library, seed: int, split: Split, lore_id: str | None) -> Lore:
    """The lore asked for, else one drawn among those of the split."""
    held_out = set(library.splits.held_out_lores)
    allowed = [
        lore for lore in library.lores if (lore.id in held_out) == (split == "test")
    ]
    if lore_id is None:
        drawn = [lore for lore in allowed if lore.drawn]
        if not drawn:
            raise ValueError(f"no lore to draw for the {split} split")
        # Consecutive seeds go through every lore before repeating one, in an order
        # shuffled once per round: a batch of seeds is balanced.
        round_, position = divmod(seed, len(drawn))
        order = random.Random(f"{round_}|lores").sample(drawn, len(drawn))
        return order[position]
    lore = next((lore for lore in library.lores if lore.id == lore_id), None)
    if lore is None:
        raise ValueError(f"unknown lore {lore_id}")
    if lore not in allowed:
        raise ValueError(f"lore {lore_id} is not in the {split} split")
    return lore


def with_names(label: str, text: str, names: dict[str, str]) -> str:
    """Replace {slot} by the name of whoever fills it."""
    try:
        return text.format_map(names)
    except KeyError as error:
        raise ValueError(f"{label}: unknown slot {error}") from error

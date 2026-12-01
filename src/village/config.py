"""Load the YAML files and check that they refer to things that exist."""

from pathlib import Path
from typing import Any
from scipy.stats import truncnorm

import random
import json
import numpy as np

from models.content import Character

import yaml
# from village.models.content import (
#     Character,
#     Give,
#     Intervention,
#     Relationship,
#     ResolvedConfig,
#     Scenario,
#     World,
#     WorldEvent,
# )
# from village.world.graph import LocationGraph


# def load_config(scenario_path: Path, config_dir: Path | None = None) -> ResolvedConfig:
#     """Load a scenario with its world and cast.

#     By default the world and cards are looked up next to the scenarios folder.
#     """
#     root = config_dir or scenario_path.resolve().parent.parent
#     scenario = Scenario.model_validate(_read_yaml(scenario_path))
#     world = World.model_validate(_read_yaml(root / "world.yaml"))
#     cards = [
#         Character.model_validate(_read_yaml(path))
#         for path in sorted((root / "characters").glob("*.yaml"))
#     ]
#     by_id = {card.id: card for card in cards}
#     unknown = [npc for npc in scenario.cast if npc not in by_id]
#     if unknown:
#         raise ValueError(f"cast members without a card: {unknown}")
#     for card in cards:
#         _require(f"relationships of {card.id}", card.relationships, set(by_id))
#     cast = [by_id[npc] for npc in scenario.cast]
#     # People outside the cast do not exist in this run, so nobody knows them.
#     for card in cast:
#         card.relationships = {
#             npc: rel for npc, rel in card.relationships.items() if npc in scenario.cast
#         }
#     config = ResolvedConfig(world=world, characters=cast, scenario=scenario)
#     check_config(config)
#     return config


# def check_config(config: ResolvedConfig) -> None:
#     """Raise ValueError when ids do not match up."""
#     locations = _unique("location", [loc.id for loc in config.world.locations])
#     items = _unique("item", [item.id for item in config.world.items])
#     _unique("character", [card.id for card in config.characters])
#     for edge in config.world.edges:
#         _require(f"edge {edge}", edge, locations)
#     LocationGraph(config.world).check_connected()

#     owned = [item for card in config.characters for item in card.inventory]
#     _unique("owned item", owned)
#     for card in config.characters:
#         places = (card.home, card.workplace, card.start_location)
#         _require(f"places of {card.id}", places, locations)
#         _require(f"inventory of {card.id}", card.inventory, items)
#     for item in config.world.items:
#         if item.location is not None:
#             _require(f"location of {item.id}", [item.location], locations)
#             if item.id in owned:
#                 raise ValueError(f"item {item.id} is both owned and lying somewhere")

#     ticks_per_day = config.scenario.settings.ticks_per_day
#     cast = set(config.scenario.cast)
#     for intervention in config.scenario.interventions:
#         _check_intervention(intervention, cast, locations, items)
#         if intervention.tick_of_day >= ticks_per_day:
#             raise ValueError(f"{intervention.seed_id}: tick_of_day is out of range")


# def _check_intervention(
#     intervention: Intervention, cast: set[str], locations: set[str], items: set[str]
# ) -> None:
#     label = f"intervention {intervention.seed_id}"
#     if not isinstance(intervention, WorldEvent):
#         _require(label, [intervention.target], cast)
#         if isinstance(intervention, Give):
#             _require(label, [intervention.item], items)
#         return
#     _require(label, intervention.witnesses, cast)
#     _require(label, intervention.add_items + intervention.remove_items, items)
#     if intervention.location is not None:
#         _require(label, [intervention.location], locations)
#     elif intervention.add_items:
#         raise ValueError(f"{label}: add_items needs a location")


# def _read_yaml(path: Path) -> Any:
#     return yaml.safe_load(path.read_text(encoding="utf-8"))


# def _unique(label: str, ids: list[str]) -> set[str]:
#     if len(set(ids)) != len(ids):
#         raise ValueError(f"duplicate {label} id in {ids}")
#     return set(ids)


# def _require(label: str, ids: Any, known: set[str]) -> None:
#     unknown = [item for item in ids if item not in known]
#     if unknown:
#         raise ValueError(f"{label}: unknown ids {unknown}")


def create_characters(roles: dict[str, int], config_dir: Path) -> list[Character]:
    """Create a list of random characters."""
    characters = []
    taken_names = set()
    with open(config_dir, "r") as file:
        charaters_data = json.load(file)["character_options"]

    for role, count in roles.items():
        villager_count = 0
        for _ in range(count):
            # Role in village

            # Name generation: pick a random first and last name, but avoid duplicates
            first_name_id, last_name_id = random.randint(0, len(charaters_data["first_names"]) - 1), random.randint(0, len(charaters_data["last_names"]) - 1)
            while (first_name_id, last_name_id) in taken_names:
                first_name_id, last_name_id = random.randint(0, len(charaters_data["first_names"]) - 1), random.randint(0, len(charaters_data["last_names"]) - 1)
            taken_names.add((first_name_id, last_name_id))
            new_char_name = charaters_data["first_names"][first_name_id] + " " + charaters_data["last_names"][last_name_id]
            new_char_id = new_char_name.replace(' ', '_').lower()


            # Sociability profile
            levels = list(charaters_data["sociability"])               # ["hateful", ..., "loving"]
            level = random.choices(levels, weights=[1, 2, 3, 2, 1])[0]
            new_char_sociability = level                               # nom du niveau
            new_char_sociability_distribution = charaters_data["sociability"][level]   # {"mu": .., "sigma": ..}

            # Personality traits
            new_char_traits = random.sample(charaters_data["personality_traits"], k=random.randint(1, 3))

            # House name generation: based on role and a counter to avoid duplicates
            if role == "villager":
                villager_count += 1
                house_name = "Villager " + str(villager_count) + "'s house" 
            elif role == "baker apprentice":
                house_name = "Baker's house"
            else:
                house_name = role.capitalize() + "'s house"

            new_char = Character(id=new_char_id, name=new_char_name, role=role, sociability=new_char_sociability, sociability_distribution=new_char_sociability_distribution, traits=new_char_traits, home=house_name)

            # Assign a speech pattern to the character
            if random.random() < 0.1: # 10% chance to have a speech pattern
                new_char.speech_style = random.choice(charaters_data["speech"])

            characters.append(new_char)

    return characters

def get_relationship_score(distribution, rng= None) -> int:
    """Score d'amitié dans [0, 10] pour une autre personne."""

    LOW, HIGH = 0, 10
    mu, sigma = distribution["mu"], distribution["sigma"]
    a, b = (LOW - mu) / sigma, (HIGH - mu) / sigma   # bornes en écarts-types
    return truncnorm.rvs(a, b, loc=mu, scale=sigma, random_state=rng)


def create_relationships(characters: list[Character]) -> list[Character]:
    """Create random relationships between characters."""
    for char in characters:
        for other_char in characters:
            if char.id != other_char.id:
                char.relationships[other_char.id] = round(get_relationship_score(char.sociability_distribution, np.random.default_rng()))

    return characters

def default_note(score: int) -> str:
    scores_notes = {
        2: "Very negative",
        3: "Negative",
        4: "Slightly negative",
        5: "Neutral",
        6: "Slightly positive",
        7: "Positive",
        8: "Very positive",
    }

    return scores_notes.get(score, "To be backstoried")

def create_village(roles: dict[str, int], config_dir: Path,village_name: str, is_Test : bool = False):
    """Create a village with random characters and relationships."""
    characters = create_characters(roles, config_dir)
    characters = create_relationships(characters)

    with open(config_dir, "r") as file:
        seeds = json.load(file)["seeds"]

    seed = random.randint(1,6)

    seed_desc = seeds[str(seed)]

    if is_Test:
        split = "test"
    else:
        split = "train"

    world = {
        "seed": seed,
        "description": seed_desc,
        "split": split,
        "characters": [],
        "relationships": {},
    }

    for c in characters:
        entry = {
            "id": c.id,
            "name": c.name,
            "role": c.role,
            "sociability": c.sociability,
            "traits": list(c.traits),
        }
        if c.speech_style and c.speech_style.lower() != "normal":
            entry["speech_style"] = c.speech_style
        entry["home"] = c.home
        world["characters"].append(entry)

    for a in characters:
        relations = {}
        for relation in a.relationships.items():
            b, score = relation
            relations[b] = {"score": score, "note": default_note(score)}
        world["relationships"][a.id] = relations

    save_world_yaml(world, Path(f"config/villages/{village_name}.yaml"))


def save_world_yaml(world: dict, path: Path) -> None:
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(world, f, sort_keys=False, allow_unicode=True, width=100)


if __name__ == "__main__":
    create_village({"villager" : 3, "guard" : 1, "baker" : 1, "baker apprentice" : 1, "farmer" : 1, "innkeeper" : 1}, Path("config/options.json"), "test_village", is_Test=True)
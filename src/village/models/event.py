"""An event: a village of eight characters and the lore that starts its story.

One YAML file per event, in config/events/. scripts/build_village.py writes a draft, where
the fields only a writer can fill say TODO; a model replaces them (docs/engine_overview.html),
and the engine refuses files that still contain any.
"""

from typing import Any

from pydantic import Field

from village.models.base import Content
from village.models.content import Beat, Fact, SimSettings
from village.models.village import Character, Relationship, Split

TODO = "TODO"


class Lore(Content):
    """How a story starts, with people named by slot. One entry of lores.yaml."""

    id: str
    situation: str = ""
    facts: list[Fact] = []
    schedule: list[Beat] = []  # news may use {slot}
    secrets: list[str] = []  # slots whose character must have a secret
    brief: str = ""  # for the backstory writer only, never in a prompt
    days: int = Field(default=5, ge=1)
    drawn: bool = True  # False: only used when asked for by name


class RoleGeneration(Content):
    """What a role implies for a generated character."""

    ages: tuple[int, int]
    knowledge_limits: str


class Sociability(Content):
    """Levels a character's sociability is drawn from, with their weights."""

    levels: list[float]
    weights: list[float]


class GenerationOptions(Content):
    """The content of generation.yaml."""

    first_names: list[str]
    last_names: list[str]
    sociability: Sociability
    traits_per_character: tuple[int, int]
    incompatible_traits: list[tuple[str, str]] = []
    role_traits: dict[str, list[str]] = {}  # trait -> the only roles it fits
    speech_quirk_probability: float = Field(ge=0, le=1)
    speech_quirks: list[str]
    secret_probability: float = Field(ge=0, le=1)
    roles: dict[str, RoleGeneration]


class EventCharacter(Character):
    """A character card, with the slot it fills and the house it sleeps in."""

    slot: str
    house: str | None = None

    def card(self) -> Character:
        """The card alone, as the engine sees it."""
        return Character.model_validate(self.model_dump(exclude={"slot", "house"}))


class EventFile(Content):
    """Everything a run needs besides the shared world and roles.

    Texts already use names, and facts point at character ids.
    """

    id: str
    seed: int  # of the generation; also the default seed of the runs
    split: Split
    lore: str
    days: int = Field(default=5, ge=1)
    brief: str = ""
    situation: str = ""
    facts: list[Fact] = []
    schedule: list[Beat] = []
    characters: list[EventCharacter]
    relationships: dict[str, dict[str, Relationship]]  # who -> about whom
    written_by: str | None = None  # who replaced the TODOs
    twin_of: str | None = None  # same people as this event, in another lore
    settings: SimSettings = SimSettings()


def todos(event: EventFile) -> list[str]:
    """Where TODO is still written, as readable paths."""
    found: list[str] = []
    _walk(event.model_dump(exclude={"settings"}), "", found)
    return found


def _walk(node: Any, path: str, found: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            _walk(value, f"{path}.{key}" if path else str(key), found)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            _walk(value, f"{path}[{index}]", found)
    elif isinstance(node, str) and TODO in node:
        found.append(path)

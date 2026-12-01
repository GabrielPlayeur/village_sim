"""Models for the world, the scenarios and the resolved configuration of a run."""

from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from village.models.base import Content
from village.models.village import Character, Role, Village

PromptStyle = Literal["full", "short"]


class Location(Content):
    """One node of the village graph. A house is named after who lives there."""

    id: str
    name: str
    description: str
    is_house: bool = False


class World(Content):
    """Locations, and the undirected edges between them: a star around `center`."""

    center: str
    locations: list[Location]
    edges: list[tuple[str, str]]


class RetrievalSettings(Content):
    """Weights of the memory retrieval score."""

    top_k: int = Field(default=8, ge=1)
    recency_decay: float = Field(default=0.98, gt=0, le=1)  # per tick of age
    recency_weight: float = 1.0
    importance_weight: float = 1.0
    relevance_weight: float = 1.0
    relevance: Literal["keyword", "embedding"] = "keyword"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    own_action_weight: float = 0.5  # multiplies the whole score


class SimSettings(Content):
    """Every tunable number of a run."""

    # Prompts call a tick an hour, which is only literal with 24 ticks per day.
    ticks_per_day: int = Field(default=24, ge=4)
    snapshot_every: int = Field(default=6, ge=1)
    max_turns: int = Field(default=4, ge=1)
    interrupt_importance: int = Field(default=7, ge=1, le=10)
    arrival_cooldown_ticks: int = Field(default=3, ge=0)
    arrival_min_affinity: int = Field(default=3, ge=0, le=5)
    prompt_style: PromptStyle = "full"
    temperature: float = 0.7
    max_tokens: int = 512
    reflect_max_tokens: int = 1200  # its output is much longer
    reflect_memory_limit: int = Field(default=40, ge=1)
    retrieval: RetrievalSettings = RetrievalSettings()

    @field_validator("ticks_per_day")
    @classmethod
    def _four_equal_periods(cls, value: int) -> int:
        if value % 4:
            raise ValueError("ticks_per_day must be a multiple of 4")
        return value


class _Timed(Content):
    """Common fields of god interventions.

    Scenario files point at people by slot ("guard", "villager_2"), and their texts may
    use {slot} for a name. Loading a config replaces both with the actual people.
    """

    day: int = Field(ge=1)
    tick_of_day: int = Field(ge=0)
    seed_id: str = ""  # filled by Scenario


class Whisper(_Timed):
    """Plant a rumor in one NPC's ear."""

    kind: Literal["whisper"]
    target: str
    message: str


class Inspire(_Timed):
    """Give one NPC an inner desire, written as "You want to ..."."""

    kind: Literal["inspire"]
    target: str
    desire: str


class WorldEvent(_Timed):
    """Something happens at a location, or everywhere if location is null."""

    kind: Literal["event"]
    description: str
    location: str | None = None
    witnesses: list[str] = []  # told in any case, even if they are elsewhere


Intervention = Annotated[Whisper | Inspire | WorldEvent, Field(discriminator="kind")]


class Scenario(Content):
    """One run to simulate, with any village."""

    name: str
    description: str = ""
    seed: int = 0
    days: int = Field(default=5, ge=1)
    village: str | None = None  # default village file, relative to the config folder
    interventions: list[Intervention] = []
    settings: SimSettings = SimSettings()

    @model_validator(mode="after")
    def _number_the_seeds(self) -> "Scenario":
        for number, intervention in enumerate(self.interventions, start=1):
            intervention.seed_id = f"seed_{number}"
        return self


class ResolvedConfig(Content):
    """Everything needed to reproduce a run; copied into the run folder."""

    world: World
    roles: list[Role]
    village: Village
    characters: list[Character]  # in slot order
    scenario: Scenario

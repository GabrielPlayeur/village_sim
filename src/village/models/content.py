"""Models for the world, the story of an event and the resolved configuration of a run."""

from typing import Literal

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
    normalize: bool = (
        False  # min-max each part over the candidates (agents/retrieval.py)
    )


class SimSettings(Content):
    """Every tunable number of a run."""

    # Prompts call a tick an hour, which is only literal with 24 ticks per day.
    ticks_per_day: int = Field(default=24, ge=4)
    snapshot_every: int = Field(default=6, ge=1)
    max_turns: int = Field(default=6, ge=1)
    interrupt_importance: int = Field(default=7, ge=1, le=10)
    arrival_cooldown_ticks: int = Field(default=3, ge=0)
    arrival_min_affinity: int = Field(default=3, ge=0, le=5)
    prompt_style: PromptStyle = "full"
    temperature: float = 0.7
    max_tokens: int = 512
    reflect_max_tokens: int = 1200  # its output is much longer
    reflect_memory_limit: int = Field(default=40, ge=1)
    duties: bool = True  # see sim/duties.py
    # Shorter conversations are remembered word for word, without a summarize call.
    summary_min_lines: int = Field(default=3, ge=1)
    retrieval: RetrievalSettings = RetrievalSettings()

    @field_validator("ticks_per_day")
    @classmethod
    def _four_equal_periods(cls, value: int) -> int:
        if value % 4:
            raise ValueError("ticks_per_day must be a multiple of 4")
        return value


class Fact(Content):
    """Something that only some people know when the run starts.

    In lores.yaml, `known_by` lists slots and texts may use {slot} for a name. In an
    event file, both are already replaced by the actual people.
    """

    text: str
    known_by: list[str] = Field(min_length=1)
    seed_id: str = ""  # filled by Scenario


class Beat(Content):
    """Something that happens to the whole village at a set hour (the festival begins).

    Written in the event before the run, like everything else: at that hour the news
    joins the situation and everybody hears it."""

    day: int = Field(ge=1)
    hour: int = Field(ge=6, le=23)  # awake hours: the day starts at 6, night at 0
    news: str


class Scenario(Content):
    """The story part of an event, as the engine uses it.

    Everything is set before the first tick; then the village is left alone.
    """

    name: str  # the id of the event
    lore: str = ""
    seed: int = 0
    days: int = Field(default=5, ge=1)
    situation: str = ""  # what everybody knows; it is in every prompt
    facts: list[Fact] = []
    schedule: list[Beat] = []
    settings: SimSettings = SimSettings()

    @model_validator(mode="after")
    def _number_the_seeds(self) -> "Scenario":
        for number, fact in enumerate(self.facts, start=1):
            fact.seed_id = f"seed_{number}"
        return self

    @model_validator(mode="after")
    def _beats_within_the_run(self) -> "Scenario":
        for beat in self.schedule:
            if beat.day > self.days:
                raise ValueError(f"scheduled on day {beat.day}, after the last day")
        return self


class ResolvedConfig(Content):
    """Everything needed to reproduce a run; copied into the run folder."""

    world: World
    roles: list[Role]
    village: Village
    characters: list[Character]  # in slot order
    scenario: Scenario

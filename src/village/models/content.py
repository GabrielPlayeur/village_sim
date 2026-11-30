"""Models for the YAML content: world, characters and scenarios."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PromptStyle = Literal["full", "short"]


class Content(BaseModel):
    """Base for YAML models. A typo in a key must fail loudly, not be ignored."""

    model_config = ConfigDict(extra="forbid")


class Location(Content):
    """One node of the village graph."""

    id: str
    name: str
    description: str


class Item(Content):
    """A thing that can be owned. `location` is where it starts if nobody owns it."""

    id: str
    name: str
    location: str | None = None


class World(Content):
    """Locations, the undirected edges between them, and all items."""

    locations: list[Location]
    edges: list[tuple[str, str]]
    items: list[Item] = []


class Relationship(Content):
    """How a character feels about another one at the start of the run."""

    affinity: int = Field(ge=-5, le=5)
    note: str


class Character(Content):
    """A character card."""

    id: str
    name: str
    role: str
    traits: list[str]
    speech_style: str
    goals: list[str]
    secret: str
    facts: list[str] = []
    relationships: dict[str, Relationship] = {}
    home: str
    workplace: str
    work_description: str
    start_location: str
    inventory: list[str] = []
    knowledge_limits: str


class RetrievalSettings(Content):
    """Weights of the memory retrieval score."""

    top_k: int = Field(default=8, ge=1)
    recency_decay: float = Field(default=0.98, gt=0, le=1)  # per tick of age
    recency_weight: float = 1.0
    importance_weight: float = 1.0
    relevance_weight: float = 1.0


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


class Scenario(Content):
    """One run to simulate."""

    name: str
    description: str = ""
    seed: int = 0
    days: int = Field(default=5, ge=1)
    cast: list[str]
    settings: SimSettings = SimSettings()


class ResolvedConfig(Content):
    """Everything needed to reproduce a run; copied into the run folder."""

    world: World
    characters: list[Character]
    scenario: Scenario

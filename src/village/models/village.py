"""Who lives in a village: roles, character cards, and one generated village."""

from typing import Literal

from pydantic import Field, field_validator

from village.models.base import Content

Split = Literal["train", "test"]


class Role(Content):
    """A place in village life. `count` is the number of slots for it."""

    id: str
    name: str
    description: str  # used in prompts
    workplace: str | None
    sleeps_at: Literal["workplace", "own_house"]
    count: int = Field(ge=1)
    # What the village notices after a morning or an afternoon without an hour of work
    # or craft. {name} and {period} are replaced. None: nobody depends on this role.
    neglected: str | None = None

    @property
    def slots(self) -> list[str]:
        """Slot ids, which lores use to point at people."""
        if self.count == 1:
            return [self.id]
        return [f"{self.id}_{n}" for n in range(1, self.count + 1)]


class Character(Content):
    """A character card: identity only. Relationships belong to the village."""

    id: str
    name: str
    age: int = Field(ge=1)
    role: str
    sociability: float = Field(ge=0, le=1)
    traits: list[str] = Field(min_length=2, max_length=3)
    speech_style: str
    goals: list[str] = Field(min_length=1, max_length=2)
    secret: str | None = None
    backstory: str
    routine: str = ""  # a usual day, written to fit the traits (empty: none)
    knowledge_limits: str

    @field_validator("traits")
    @classmethod
    def _distinct(cls, traits: list[str]) -> list[str]:
        if len(set(traits)) != len(traits):
            raise ValueError("the same trait is listed twice")
        return traits


class Relationship(Content):
    """How a character feels about another one at the start of the run."""

    affinity: int = Field(ge=-5, le=5)
    note: str


class Resident(Content):
    """One filled slot. Only roles that sleep in their own house have one."""

    slot: str
    character: str
    house: str | None = None


class Village(Content):
    """A cast with its houses and relationships, as read from an event file."""

    seed: int
    split: Split
    residents: list[Resident]
    relationships: dict[str, dict[str, Relationship]]  # who -> about whom


class Splits(Content):
    """What is kept aside for testing."""

    held_out_lores: list[str] = []

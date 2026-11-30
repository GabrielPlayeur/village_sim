"""What NPCs think of each other, want, and plan."""

from typing import Literal

from pydantic import BaseModel, Field

from village.models.llm_io import DayPeriod


class Opinion(BaseModel):
    """What an NPC currently thinks of another one."""

    affinity: int = Field(ge=-5, le=5)
    note: str


class Intention(BaseModel):
    """Something an NPC means to do, with the memories that caused it."""

    id: str  # int_<npc>_<day>_<n>
    npc: str
    text: str
    day: int
    active: bool = True
    origin: Literal["reflect", "inspired"] = "reflect"
    because_memory_ids: list[str] = []
    seed_ids: list[str] = []
    exposed_seed_ids: list[str] = []


class PlanSlot(BaseModel):
    """One part of an NPC's plan for a day, placed on the clock."""

    day: int
    start_tick: int
    end_tick: int  # exclusive
    time_of_day: DayPeriod
    location: str
    activity: str
    with_npc: str | None = None
    intention_id: str | None = None

    def is_current(self, tick: int) -> bool:
        """True while the slot is running."""
        return self.start_tick <= tick < self.end_tick


class Attendee(BaseModel):
    """Someone who was at a gathering."""

    npc: str
    ticks_present: int = 0
    knew_about_it: bool = False  # otherwise, there by accident


class Gathering(BaseModel):
    """A meeting proposed by an NPC for a later time of day."""

    id: str  # gath_<n>
    host: str
    purpose: str
    location: str
    day: int
    time_of_day: DayPeriod
    created_tick: int
    host_intention_id: str | None
    seed_ids: list[str] = []
    exposed_seed_ids: list[str] = []
    known_by: list[str]
    attendees: list[Attendee] = []
    status: Literal["planned", "ongoing", "ended"] = "planned"


class AffinitySnapshot(BaseModel):
    """The social graph at the end of a day (day 0 is the initial state)."""

    day: int
    affinity: dict[str, dict[str, int]]  # who -> about whom -> score
    notes: dict[str, dict[str, str]]

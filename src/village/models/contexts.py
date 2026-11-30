"""Prompt contexts: everything needed to render a prompt.

They are stored in the call log, so any logged call can be re-rendered later in
another style without re-running the simulation.
"""

from pydantic import BaseModel

from village.models.activity import Activity, Trigger
from village.models.content import Character
from village.models.llm_io import Action
from village.models.memory import MemoryEntry
from village.models.social import Intention, PlanSlot


class ClockView(BaseModel):
    """The current time, as shown to an NPC."""

    tick: int
    day: int
    time_of_day: str


class Named(BaseModel):
    """An id with its display name."""

    id: str
    name: str


class PersonView(Named):
    """Another NPC as seen by the one being prompted."""

    role: str
    affinity: int
    note: str


class Line(BaseModel):
    """One line of a conversation."""

    speaker: str
    text: str


class NextStep(BaseModel):
    """A travel hint: which neighbor leads to a place the NPC has reasons to go to."""

    goal: Named
    step: Named


class DecideContext(BaseModel):
    """Input of a `decide` prompt."""

    clock: ClockView
    card: Character
    location: Named
    location_description: str
    neighbors: list[Named]
    workplace: Named
    present: list[PersonView]
    inventory: list[Named]
    items_here: list[Named]
    memories: list[MemoryEntry]
    activity: Activity | None
    activity_remaining: int
    triggers: list[Trigger]
    intentions: list[Intention]
    plan_slot: PlanSlot | None
    next_steps: list[NextStep]
    legal_actions: list[Action]


class SpeakContext(BaseModel):
    """Input of a `speak` prompt."""

    clock: ClockView
    card: Character
    location: Named
    partner: PersonView
    transcript: list[Line]
    turns_left: int  # including this one
    memories: list[MemoryEntry]
    intentions: list[Intention]


class ReflectContext(BaseModel):
    """Input of a `reflect` prompt."""

    clock: ClockView
    card: Character
    memories: list[MemoryEntry]  # everything since the last reflection
    people: list[PersonView]
    intentions: list[Intention]
    locations: list[Named]


Context = DecideContext | SpeakContext | ReflectContext

CONTEXT_MODELS: dict[str, type[BaseModel]] = {
    "decide": DecideContext,
    "speak": SpeakContext,
    "reflect": ReflectContext,
}

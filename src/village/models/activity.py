"""What an NPC is doing, and why it is asked to decide again."""

from typing import Literal

from pydantic import BaseModel

from village.models.llm_io import Action, TaskKind

ActivityType = Literal["go_to", "talk_to", "task", "sleep"]
# Ordered by priority: the first one present is the "primary" trigger in metrics.
TRIGGER_PRIORITY = (
    "missed",
    "invited",
    "important_memory",
    "plan_slot",
    "arrival",
    "activity_ended",
)
TriggerType = Literal[
    "missed",
    "invited",
    "important_memory",
    "plan_slot",
    "arrival",
    "activity_ended",
]


class Activity(BaseModel):
    """A durative activity. Remaining time is derived from the clock, never stored."""

    type: ActivityType
    location: str
    start_tick: int
    duration: int
    task: str | None = None
    task_kind: TaskKind | None = None
    intention_id: str | None = None
    seed_ids: list[str] = []  # passed on to whoever sees it
    is_chosen: bool = True  # False for a rest imposed by the engine: nobody notices it
    destination: str | None = None  # of a walk chosen by `go_to`
    companions: list[str] = []  # who set off on the same walk

    @property
    def is_visible(self) -> bool:
        """True for tasks that people notice."""
        return self.type == "task" and self.is_chosen

    @property
    def label(self) -> str:
        """What it is, in words."""
        return self.task or self.type

    @property
    def end_tick(self) -> int:
        """First tick at which the activity is over."""
        return self.start_tick + self.duration

    def remaining(self, tick: int) -> int:
        """Ticks left, counting the given tick."""
        return max(0, self.end_tick - tick)


class Agreement(BaseModel):
    """A joint action agreed in a conversation, carried out at the next tick: the
    choice is already made, so nobody involved is asked again."""

    action: Action  # with its companions
    leader: str  # who proposed it
    tick: int  # of the conversation
    call_id: str  # of the line that accepted it
    proposal: str  # the line that proposed it


class Talk(BaseModel):
    """One conversation of the day, as the day line shows it."""

    with_name: str
    topic: str
    hour: int


class DaySoFar(BaseModel):
    """What an NPC did since the morning, as facts shown in its prompt."""

    talks: list[Talk] = []
    hours: dict[str, int] = {}  # task kind -> hours spent
    work_by_period: dict[str, int] = {}  # hours of work in each period, for duties


class Trigger(BaseModel):
    """A reason to make a `decide` call."""

    type: TriggerType
    detail: str
    npc: str | None = None
    memory_id: str | None = None


def primary_trigger(triggers: list[Trigger]) -> str:
    """The highest-priority trigger type of a decide call."""
    return min((t.type for t in triggers), key=TRIGGER_PRIORITY.index)

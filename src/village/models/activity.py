"""What an NPC is doing, and why it is asked to decide again."""

from typing import Literal

from pydantic import BaseModel

from village.models.llm_io import ActionType

ActivityType = Literal[ActionType, "sleep"]
# Ordered by priority: the first one present is the "primary" trigger in metrics.
TRIGGER_PRIORITY = (
    "important_memory",
    "gathering",
    "plan_slot",
    "arrival",
    "activity_ended",
)
TriggerType = Literal[
    "important_memory", "gathering", "plan_slot", "arrival", "activity_ended"
]


class Activity(BaseModel):
    """A durative activity. Remaining time is derived from the clock, never stored."""

    type: ActivityType
    location: str
    start_tick: int
    duration: int
    intention_id: str | None = None

    @property
    def end_tick(self) -> int:
        """First tick at which the activity is over."""
        return self.start_tick + self.duration

    def remaining(self, tick: int) -> int:
        """Ticks left, counting the given tick."""
        return max(0, self.end_tick - tick)


class Trigger(BaseModel):
    """A reason to make a `decide` call."""

    type: TriggerType
    detail: str
    npc: str | None = None
    memory_id: str | None = None
    gathering_id: str | None = None


def primary_trigger(triggers: list[Trigger]) -> str:
    """The highest-priority trigger type of a decide call."""
    return min((t.type for t in triggers), key=TRIGGER_PRIORITY.index)

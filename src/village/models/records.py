"""Records written to disk: events, LLM calls, snapshots."""

from typing import Any, Literal

from pydantic import BaseModel

from village.models.activity import Activity
from village.models.content import PromptStyle
from village.models.llm_io import Task
from village.models.memory import MemoryEntry
from village.models.social import Gathering, Intention, Opinion, PlanSlot

EventType = Literal[
    "run_started",
    "tick_started",
    "activity_started",
    "activity_ended",
    "activity_interrupted",
    "action",
    "conversation_started",
    "utterance",
    "conversation_ended",
    "confront_start",
    "memory_added",
    "rumor_learned",
    "gathering_proposed",
    "gathering_heard",
    "gathering_started",
    "gathering_ended",
    "god_whisper",
    "god_inspire",
    "god_event",
    "god_give",
    "reflect",
    "sleep_started",
    "run_ended",
]


class Event(BaseModel):
    """One line of events.jsonl. Contains no wall-clock value, for reproducibility."""

    seq: int
    tick: int
    type: EventType
    actors: list[str]
    payload: dict[str, Any]


class Message(BaseModel):
    """One chat message."""

    role: Literal["system", "user", "assistant"]
    content: str


class CallRecord(BaseModel):
    """One line of calls.jsonl: a complete LLM call."""

    call_id: str
    task: Task
    npc: str
    tick: int
    prompt_style: PromptStyle
    context: dict[str, Any]
    messages: list[Message]
    raw_output: str
    parsed_output: dict[str, Any]
    valid: bool
    errors: list[str]  # one error type per failed attempt
    retry_count: int
    failed_outputs: list[str]
    latency_s: float
    prompt_tokens: int | None
    completion_tokens: int | None
    model: str
    temperature: float


class NpcSnapshot(BaseModel):
    """Full state of one NPC."""

    location: str
    inventory: list[str]
    activity: Activity | None
    memories: list[MemoryEntry]
    opinions: dict[str, Opinion]
    intentions: list[Intention]
    plan: list[PlanSlot]


class Snapshot(BaseModel):
    """Full world state at the end of a tick."""

    tick: int
    day: int
    time_of_day: str
    npcs: dict[str, NpcSnapshot]
    gatherings: list[Gathering]
    location_items: dict[str, list[str]]

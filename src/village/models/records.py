"""Records written to disk: events, LLM calls, snapshots."""

from typing import Any, Literal

from pydantic import BaseModel

from village.models.activity import Activity
from village.models.content import PromptStyle
from village.models.llm_io import CallTask
from village.models.memory import MemoryEntry
from village.models.social import Intention, Opinion, PlanSlot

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
    "memory_added",
    "memory_refreshed",
    "fact_given",
    "announced",
    "duty_neglected",
    "reflect",
    "examined",
    "sleep_started",
    "run_stopped",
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
    task: CallTask
    npc: str
    tick: int
    prompt_style: PromptStyle
    context: dict[str, Any]
    messages: list[Message]
    raw_output: str
    parsed_output: dict[str, Any]
    whisper: bool | None  # of a speak call, for easy filtering
    valid: bool
    errors: list[str]  # one error type per failed attempt
    retry_count: int
    failed_outputs: list[str]
    latency_s: float
    prompt_tokens: int | None  # all attempts together, like the next ones
    cached_tokens: int | None = None  # part of prompt_tokens read from the cache
    completion_tokens: int | None
    thinking: bool = False  # some attempt reasoned before answering: should never be
    reasoning_tokens: int | None = None  # part of completion_tokens: should be 0
    cost_usd: float | None = None  # billed by the backend, all attempts
    model: str  # as requested
    served_model: str | None  # as reported by the backend
    provider: str | None = None  # who served it, behind a router
    temperature: float


class NpcSnapshot(BaseModel):
    """Full state of one NPC."""

    location: str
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

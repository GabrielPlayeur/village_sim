"""Memory entries."""

from typing import Literal

from pydantic import BaseModel, Field

MemoryKind = Literal["observation", "heard", "conversation", "own_action"]

# Simple per-kind heuristic. Callers may override it for special cases.
DEFAULT_IMPORTANCE: dict[str, int] = {
    "observation": 2,
    "own_action": 2,
    "conversation": 4,
    "heard": 5,
}


class MemoryEntry(BaseModel):
    """One thing an NPC remembers. Ids are short so models can copy them reliably."""

    id: str
    tick: int
    kind: MemoryKind
    content: str
    source: str
    importance: int = Field(ge=1, le=10)


class Opinion(BaseModel):
    """What an NPC currently thinks of another one."""

    affinity: int = Field(ge=-5, le=5)
    note: str

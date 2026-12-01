"""Memory entries and rumors."""

from typing import Literal

from pydantic import BaseModel, Field

MemoryKind = Literal[
    "observation",
    "overheard",
    "heard",
    "whispered",
    "rumor",
    "conversation",
    "own_action",
    "desire",
]
# How an NPC learned a rumor.
Via = Literal["god", "told", "whispered", "overheard"]

# Simple per-kind heuristic. Callers may override it for special cases.
DEFAULT_IMPORTANCE: dict[str, int] = {
    "observation": 2,
    "overheard": 2,
    "own_action": 2,
    "conversation": 4,
    "heard": 5,
    "whispered": 6,
    "rumor": 8,
    "desire": 9,
}
# Of a rumor that is new to the NPC. Overhearing stays below the default interruption
# level, so that one line does not wake up a whole tavern.
RUMOR_IMPORTANCE: dict[Via, int] = {
    "overheard": 6,
    "told": 8,
    "whispered": 9,
    "god": 10,
}


class MemoryEntry(BaseModel):
    """One thing an NPC remembers. Ids are short so models can copy them reliably.

    `tick` is the last time it happened: an identical memory is refreshed, not repeated.
    """

    id: str
    tick: int
    kind: MemoryKind
    content: str
    source: str
    importance: int = Field(ge=1, le=10)
    seed_ids: list[str] = []  # god seeds this memory comes from
    rumor_id: str | None = None


class Rumor(BaseModel):
    """A rumor as the god whispered it."""

    id: str
    seed_id: str
    original_text: str
    created_tick: int
    first_target: str


class RumorVersion(BaseModel):
    """The first version of a rumor that an NPC heard, which is the one it retells."""

    rumor_id: str
    holder: str
    text: str
    learned_from: str
    via: Via
    tick: int

"""Memory entries.

There is no separate record of rumors: what someone was told is a memory like any other,
and the starting facts it comes from are in its seed_ids.
"""

from typing import Literal

from pydantic import BaseModel, Field

MemoryKind = Literal[
    "observation",
    "overheard",
    "heard",
    "whispered",
    "conversation",
    "own_action",
    "background",
    "finding",  # what a close look showed (sim/examining.py): a truth, it does not fade
]

# Simple per-kind heuristic. Callers may override it for special cases.
DEFAULT_IMPORTANCE: dict[str, int] = {
    "observation": 2,
    "overheard": 2,
    "own_action": 2,
    "conversation": 4,
    "heard": 5,
    "whispered": 6,
    "background": 8,
    "finding": 6,
}
# Of a line that carries a starting fact the hearer did not know yet. Overhearing stays
# below the default interruption level, so that one line does not wake up a whole tavern.
NEWS_IMPORTANCE: dict[MemoryKind, int] = {
    "overheard": 6,
    "heard": 8,
    "whispered": 9,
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
    seed_ids: list[str] = []  # starting facts this memory comes from

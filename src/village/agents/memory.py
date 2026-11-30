"""Per-NPC memory store."""

from typing import Any

from village.models.memory import DEFAULT_IMPORTANCE, MemoryEntry, MemoryKind


class MemoryStore:
    """An append-only list of memories with short ids (m1, m2, ...)."""

    def __init__(self) -> None:
        self.entries: list[MemoryEntry] = []

    def add(
        self,
        tick: int,
        kind: MemoryKind,
        content: str,
        source: str,
        importance: int | None = None,
        **links: Any,
    ) -> MemoryEntry:
        """Store a memory. `links` are the optional seed, rumor and gathering ids."""
        entry = MemoryEntry(
            id=f"m{len(self.entries) + 1}",
            tick=tick,
            kind=kind,
            content=content,
            source=source,
            importance=importance or DEFAULT_IMPORTANCE[kind],
            **links,
        )
        self.entries.append(entry)
        return entry

    def get(self, memory_id: str) -> MemoryEntry:
        """The memory with this id."""
        return next(entry for entry in self.entries if entry.id == memory_id)

"""Per-NPC memory store."""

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
    ) -> MemoryEntry:
        """Store a memory. Importance defaults to the heuristic of its kind."""
        entry = MemoryEntry(
            id=f"m{len(self.entries) + 1}",
            tick=tick,
            kind=kind,
            content=content,
            source=source,
            importance=importance or DEFAULT_IMPORTANCE[kind],
        )
        self.entries.append(entry)
        return entry

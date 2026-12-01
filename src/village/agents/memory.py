"""Per-NPC memory store."""

from collections.abc import Iterable
from typing import Any

from village.models.memory import DEFAULT_IMPORTANCE, MemoryEntry, MemoryKind
from village.models.provenance import merge


class MemoryStore:
    """Memories with short ids (m1, m2, ...), from the least to the most recent."""

    def __init__(self) -> None:
        self.entries: list[MemoryEntry] = []
        self._by_content: dict[str, MemoryEntry] = {}

    def add(
        self,
        tick: int,
        kind: MemoryKind,
        content: str,
        source: str,
        importance: int | None = None,
        **links: Any,
    ) -> tuple[MemoryEntry, bool]:
        """Store a memory, or refresh the identical one. Tells whether it is new.

        `links` are the optional seed_ids and rumor_id.
        """
        importance = importance or DEFAULT_IMPORTANCE[kind]
        known = self._by_content.get(content)
        if known is not None:
            self._refresh(known, tick, importance, **links)
            return known, False
        entry = MemoryEntry(
            id=f"m{len(self.entries) + 1}",
            tick=tick,
            kind=kind,
            content=content,
            source=source,
            importance=importance,
            **links,
        )
        self.entries.append(entry)
        self._by_content[content] = entry
        return entry, True

    @classmethod
    def of(cls, entries: list[MemoryEntry]) -> "MemoryStore":
        """A store holding these memories, in this order."""
        store = cls()
        store.entries = list(entries)
        store._by_content = {entry.content: entry for entry in entries}
        return store

    def get(self, memory_id: str) -> MemoryEntry:
        """The memory with this id."""
        return next(entry for entry in self.entries if entry.id == memory_id)

    def _refresh(
        self,
        entry: MemoryEntry,
        tick: int,
        importance: int,
        seed_ids: Iterable[str] = (),
        rumor_id: str | None = None,
    ) -> None:
        """It happened again: it is recent now, and may have new causes."""
        entry.tick = tick
        entry.importance = max(entry.importance, importance)
        entry.seed_ids = merge(entry.seed_ids, seed_ids)
        entry.rumor_id = entry.rumor_id or rumor_id
        self.entries.remove(entry)
        self.entries.append(entry)

"""Choose which memories go into a prompt."""

import re
from collections.abc import Callable

from village.models.content import RetrievalSettings
from village.models.memory import MemoryEntry

RelevanceFn = Callable[[str, str], float]

_STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "had",
        "has",
        "he",
        "her",
        "his",
        "i",
        "in",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "she",
        "so",
        "that",
        "the",
        "their",
        "them",
        "they",
        "this",
        "to",
        "was",
        "we",
        "were",
        "with",
        "you",
        "your",
    ]
)


def keyword_overlap(query: str, text: str) -> float:
    """Share of the query's keywords found in the text, between 0 and 1."""
    wanted = keywords(query)
    return len(wanted & keywords(text)) / len(wanted) if wanted else 0.0


def score(
    memory: MemoryEntry,
    query: str,
    tick: int,
    settings: RetrievalSettings,
    relevance: RelevanceFn = keyword_overlap,
) -> float:
    """Weighted sum of recency, importance and relevance, each between 0 and 1."""
    total = (
        settings.recency_weight * settings.recency_decay ** _age(memory, tick)
        + settings.importance_weight * memory.importance / 10
        + settings.relevance_weight * relevance(query, memory.content)
    )
    # What an NPC did itself is plentiful, and rarely worth telling.
    return total * (settings.own_action_weight if memory.kind == "own_action" else 1)


def _age(memory: MemoryEntry, tick: int) -> int:
    """What a villager knew before the story began (background) does not fade: at 0.98
    per tick it was never recalled after day 1, and the scenario's secret was lost."""
    return 0 if memory.kind == "background" else tick - memory.tick


def retrieve(
    memories: list[MemoryEntry],
    query: str,
    tick: int,
    settings: RetrievalSettings,
    relevance: RelevanceFn = keyword_overlap,
) -> list[MemoryEntry]:
    """Top-k memories, best first. Pass another `relevance` to use embeddings."""
    # Sorting keeps the order of ties (even with reverse=True), so reversing first
    # makes the most recent memory win.
    ranked = sorted(
        reversed(memories),
        key=lambda memory: score(memory, query, tick, settings, relevance),
        reverse=True,
    )
    return ranked[: settings.top_k]


def keywords(text: str) -> set[str]:
    """Lower-case words of a text, without the common ones."""
    return set(re.findall(r"[a-z]+", text.lower())) - _STOPWORDS

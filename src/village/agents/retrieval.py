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


def _parts(
    memory: MemoryEntry,
    query: str,
    tick: int,
    settings: RetrievalSettings,
    relevance: RelevanceFn,
) -> tuple[float, float, float]:
    """Recency, importance and relevance, each between 0 and 1."""
    return (
        settings.recency_decay ** _age(memory, tick),
        memory.importance / 10,
        relevance(query, memory.content),
    )


def _age(memory: MemoryEntry, tick: int) -> int:
    """What a villager knew before the story began (background) and what it saw with its
    own eyes on a close look (finding) do not fade: they are truths, not gossip. Fading,
    the scenario's secret was never recalled after day 1, and the one who found the
    false bottom of a cart had it in no prompt the next day."""
    return 0 if memory.kind in ("background", "finding") else tick - memory.tick


def _stretch(column: list[float]) -> list[float]:
    """Min-max over the candidates: the best is 1, the worst 0, all equal is 0."""
    low, high = min(column), max(column)
    return [(x - low) / (high - low) if high > low else 0.0 for x in column]


def retrieve(
    memories: list[MemoryEntry],
    query: str,
    tick: int,
    settings: RetrievalSettings,
    relevance: RelevanceFn = keyword_overlap,
) -> list[MemoryEntry]:
    """Top-k memories by the weighted sum of recency, importance and relevance. Pass
    another `relevance` to use embeddings.

    With `normalize`, each part is stretched to 0..1 over the candidates first, so that
    the weights mean what they say: raw keyword relevance is mostly below 0.15 while
    recency and importance span most of 0..1, so relevance hardly counted."""
    # Sorting keeps the order of ties (even with reverse=True), so reversing first
    # makes the most recent memory win.
    pool = list(reversed(memories))
    if not pool:
        return []
    parts = [_parts(m, query, tick, settings, relevance) for m in pool]
    columns = [list(column) for column in zip(*parts)]
    if settings.normalize:
        columns = [_stretch(column) for column in columns]
    weights = (
        settings.recency_weight,
        settings.importance_weight,
        settings.relevance_weight,
    )
    scores = [
        sum(w * column[i] for w, column in zip(weights, columns))
        # What an NPC did itself is plentiful, and rarely worth telling.
        * (settings.own_action_weight if memory.kind == "own_action" else 1)
        for i, memory in enumerate(pool)
    ]
    order = sorted(range(len(pool)), key=lambda i: scores[i], reverse=True)
    return [pool[i] for i in order[: settings.top_k]]


def keywords(text: str) -> set[str]:
    """Lower-case words of a text, without the common ones."""
    return set(re.findall(r"[a-z]+", text.lower())) - _STOPWORDS

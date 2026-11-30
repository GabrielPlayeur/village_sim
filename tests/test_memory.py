"""Memory retrieval ordering."""

from village.agents.memory import MemoryStore
from village.agents.retrieval import keyword_overlap, retrieve
from village.models.content import RetrievalSettings

SETTINGS = RetrievalSettings(top_k=2)


def _store(*entries):
    store = MemoryStore()
    for tick, content, importance in entries:
        store.add(tick, "observation", content, "x", importance)
    return store.entries


def _contents(memories):
    return [memory.content for memory in memories]


def test_recent_memories_come_first():
    entries = _store((0, "old", 5), (50, "new", 5))
    assert _contents(retrieve(entries, "", 50, SETTINGS)) == ["new", "old"]


def test_important_memories_come_first():
    entries = _store((5, "vital", 10), (5, "minor", 1))
    assert _contents(retrieve(entries, "", 5, SETTINGS)) == ["vital", "minor"]


def test_relevant_memories_come_first():
    entries = _store((5, "the stolen ring", 5), (5, "the weather", 5))
    assert (
        _contents(retrieve(entries, "stolen ring", 5, SETTINGS))[0] == "the stolen ring"
    )


def test_only_top_k_are_kept():
    entries = _store(*[(i, f"memory {i}", 5) for i in range(10)])
    assert len(retrieve(entries, "", 10, SETTINGS)) == 2


def test_ties_prefer_the_newest():
    entries = _store((5, "first", 5), (5, "second", 5))
    assert _contents(retrieve(entries, "", 5, SETTINGS)) == ["second", "first"]


def test_relevance_function_can_be_swapped():
    entries = _store((5, "aaa", 5), (5, "bbb", 5))
    best = retrieve(entries, "q", 5, SETTINGS, relevance=lambda q, t: float(t == "aaa"))
    assert best[0].content == "aaa"


def test_keyword_overlap_ignores_stopwords():
    assert keyword_overlap("the ring", "the cow") == 0
    assert keyword_overlap("the ring", "a ring") == 1

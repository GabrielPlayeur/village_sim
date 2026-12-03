"""Memory retrieval ordering."""

from conftest import events_of

from village.agents.contexts import decide_context
from village.agents.memory import MemoryStore
from village.agents.retrieval import keyword_overlap, retrieve
from village.models.content import RetrievalSettings
from village.models.memory import DEFAULT_IMPORTANCE, NEWS_IMPORTANCE
from village.models.social import Intention
from village.sim.perception import remember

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


def test_identical_memories_are_refreshed():
    store = MemoryStore()
    store.add(1, "observation", "Mara is singing.", "mara", 2)
    store.add(2, "observation", "It rains.", "x")
    entry, is_new = store.add(5, "observation", "Mara is singing.", "mara", 6)
    assert not is_new
    assert (entry.id, entry.tick, entry.importance) == ("m1", 5, 6)
    assert [m.content for m in store.entries] == ["It rains.", "Mara is singing."]
    new, is_new = store.add(6, "observation", "Something else.", "x")
    assert is_new and new.id == "m3"


def test_refreshing_never_lowers_importance():
    store = MemoryStore()
    store.add(1, "observation", "Fire!", "x", 9)
    entry, _ = store.add(2, "observation", "Fire!", "x", 2)
    assert entry.importance == 9


def test_a_repeated_important_memory_does_not_interrupt_again(sim):
    mara = sim.state.npcs["mara"]
    remember(sim, mara, "observation", "Fire!", "x", 9)
    mara.pending_triggers.clear()
    remember(sim, mara, "observation", "Fire!", "x", 9)
    assert mara.pending_triggers == []
    assert len(events_of(sim, "memory_added")) == 1
    assert len(events_of(sim, "memory_refreshed")) == 1


def test_own_actions_weigh_less():
    store = MemoryStore()
    store.add(5, "observation", "I saw a cow.", "x", 4)
    store.add(5, "own_action", "I milked a cow.", "x", 5)
    best = retrieve(store.entries, "cow", 5, SETTINGS)
    assert best[0].kind == "observation"


def test_importance_order():
    """Overheard < told < whispered to me."""
    level = DEFAULT_IMPORTANCE
    assert level["overheard"] < level["heard"] < level["whispered"]
    news = NEWS_IMPORTANCE
    assert news["overheard"] < news["heard"] < news["whispered"]


def test_what_was_known_before_the_story_does_not_fade():
    """On day 3 the scenario's secret must still beat yesterday's gossip."""
    store = MemoryStore()
    store.add(0, "background", "the guard takes silver", "background", 8)
    store.add(40, "overheard", "gossip about bread", "x", 8)
    assert _contents(retrieve(store.entries, "", 60, SETTINGS))[0] == (
        "the guard takes silver"
    )


def test_normalizing_lets_relevance_count():
    """Raw keyword relevance is small (0.1 here) and loses to a bit of recency; stretched
    to 0..1 over the candidates, it weighs as much as recency."""
    store = MemoryStore()
    store.add(5, "observation", "the stolen ring", "x", 5)
    store.add(0, "observation", "a quiet morning", "x", 5)
    store.add(20, "observation", "the weather", "x", 5)
    query = "ring cart horse mill road ford purse wool lantern fence"
    one = RetrievalSettings(top_k=1)
    assert _contents(retrieve(store.entries, query, 20, one)) == ["the weather"]
    stretched = RetrievalSettings(top_k=1, normalize=True)
    assert _contents(retrieve(store.entries, query, 20, stretched)) == [
        "the stolen ring"
    ]


def test_what_the_npc_is_after_brings_its_memories_back(sim):
    """Hilda means to read the rut: yesterday's rut beats the hour's chatter."""
    mara = sim.state.npcs["mara"]
    mara.memories.add(20, "observation", "a rut by the fence heading north", "x", 5)
    for n in range(8):
        mara.memories.add(29, "observation", f"chatter number {n}", "x", 5)
    sim.state.tick = 30

    def recalled():
        context = decide_context(sim.state, sim.settings, mara, [])
        return [m.content for m in context.memories]

    assert "a rut by the fence heading north" not in recalled()
    mara.intentions = [Intention(id="i", npc="mara", text="Read the rut", day=1)]
    assert "a rut by the fence heading north" in recalled()


def test_a_finding_does_not_fade():
    store = MemoryStore()
    store.add(0, "finding", "a false bottom under the straw", "x", 6)
    store.add(40, "overheard", "gossip about bread", "x", 6)
    assert _contents(retrieve(store.entries, "", 60, SETTINGS))[0] == (
        "a false bottom under the straw"
    )


def test_everybody_knows_who_lives_in_the_village(sim):
    """So that a made-up name can be called a lie."""
    situation = sim.state.situation
    assert "Nobody else lives in the village." in situation
    assert all(npc.name in situation for npc in sim.state.npcs.values())
    # Every place too (a "mill door" from a lie is then made up), and nights are slept.
    assert "the bakery" in situation and "there is no other place" in situation
    assert "a house" not in situation
    assert situation.endswith("At night everyone sleeps at home.")

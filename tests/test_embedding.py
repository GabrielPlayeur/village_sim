"""Relevance by embeddings, with a fake embedder."""

import builtins

import pytest
from conftest import run_ticks

from village.agents.contexts import decide_context
from village.agents.embedding import EmbeddingRelevance, load_relevance
from village.models.activity import Trigger
from village.models.content import RetrievalSettings
from village.sim.perception import remember


class FakeEmbedder:
    """Texts about food point one way, all others another way."""

    def __init__(self):
        self.calls = []

    def __call__(self, text):
        self.calls.append(text)
        is_food = any(word in text for word in ("bread", "cake", "hungry"))
        return [1.0, 0.0] if is_food else [0.0, 1.0]


def test_similar_meanings_are_relevant():
    relevance = EmbeddingRelevance(FakeEmbedder())
    assert relevance("hungry", "a fresh cake") == 1
    assert relevance("hungry", "a fresh coat") == 0


def test_each_text_is_embedded_once():
    embed = FakeEmbedder()
    relevance = EmbeddingRelevance(embed)
    for text in ("bread", "coat", "bread"):
        relevance.index(text)
    for text in ("bread", "coat"):
        relevance("hungry", text)
    assert embed.calls == ["bread", "coat", "hungry"]


def test_memories_are_embedded_when_written_and_used_by_prompts(sim):
    embed = FakeEmbedder()
    sim.embedding = sim.state.relevance = EmbeddingRelevance(embed)
    sim.settings.retrieval.top_k = 1
    mara = sim.state.npcs["mara"]
    mara.location = "house_2"
    remember(sim, mara, "observation", "a fresh cake", "x")
    remember(sim, mara, "observation", "a fresh coat", "x")
    remember(sim, mara, "observation", "a fresh coat", "x")  # refreshed
    assert embed.calls == ["a fresh cake", "a fresh coat"]
    sim.state.npcs["mara"].pending_triggers.clear()
    trigger = Trigger(type="activity_ended", detail="You are hungry.")
    context = decide_context(sim.state, sim.settings, mara, [trigger])
    assert [m.content for m in context.memories] == ["a fresh cake"]
    run_ticks(sim, 2)


def test_keywords_are_the_default(sim):
    assert load_relevance(RetrievalSettings()) is None
    assert sim.embedding is None


def test_a_missing_package_is_explained(monkeypatch):
    real = builtins.__import__

    def fake(name, *args, **kwargs):
        if name == "sentence_transformers":
            raise ImportError
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake)
    with pytest.raises(RuntimeError, match="embeddings"):
        load_relevance(RetrievalSettings(relevance="embedding"))

"""Conversations: limits, memories, and who decides."""

import pytest
from conftest import events_of, run_ticks, say

from village.models.llm_io import Action


@pytest.fixture
def talking(sim):
    """Mara will talk to Tom at tick 0."""
    sim.state.npcs["tom"].location = "tavern"
    sim.controller.actions["mara"] = [Action(type="talk_to", target="tom")]
    return sim


def test_turn_limit(talking):
    talking.controller.lines = [say(f"line {i}") for i in range(10)]
    run_ticks(talking, 1)
    assert len(events_of(talking, "utterance")) == 4
    assert events_of(talking, "conversation_ended")[0].payload["why"] == "turn_limit"
    speakers = [e.actors[0] for e in events_of(talking, "utterance")]
    assert speakers == ["mara", "tom", "mara", "tom"]


def test_early_end(talking):
    talking.controller.lines = [say("Hello."), say("Not now.", end=True)]
    run_ticks(talking, 1)
    ended = events_of(talking, "conversation_ended")[0].payload
    assert ended["turns"] == 2
    assert ended["ended_by"] == "tom"


def test_both_sides_remember_the_lines(talking):
    talking.controller.lines = [say("The well is cursed.", end=True)]
    run_ticks(talking, 1)
    memories = {
        npc: [m.content for m in talking.state.npcs[npc].memories.entries]
        for npc in ("mara", "tom")
    }
    assert "Mara told me: The well is cursed." in memories["tom"]
    assert "I told Tom: The well is cursed." in memories["mara"]


def test_bystanders_see_but_do_not_overhear(talking):
    talking.state.npcs["greta"].location = "tavern"
    talking.controller.lines = [say("A deep secret.", end=True)]
    run_ticks(talking, 1)
    contents = [m.content for m in talking.state.npcs["greta"].memories.entries]
    assert "Mara and Tom talked together." in contents
    assert not any("deep secret" in content for content in contents)


def test_addressed_npc_keeps_its_activity(talking):
    """Tom is mid-activity when Mara addresses him: no decide call, no reset."""
    talking.controller.actions = {
        "tom": [Action(type="rest", duration=6)],
        "mara": [Action(type="rest", duration=1), Action(type="talk_to", target="tom")],
    }
    run_ticks(talking, 2)
    assert talking.controller.who_decided(1) == ["mara"]
    assert talking.state.npcs["tom"].activity.end_tick == 6
    assert len(events_of(talking, "conversation_started")) == 1

"""Gatherings and confrontations."""

import pytest
from conftest import events_of, run_ticks, say

from village.agents.contexts import decide_context, reflect_context
from village.agents.prompts import render
from village.models.llm_io import Action
from village.recording.metrics import confrontation_metrics, gathering_metrics
from village.sim.triggers import is_relevant_arrival

AFTERNOON = 6


@pytest.fixture
def planned(sim):
    """Mara plans a feast at the inn for the same afternoon, then tells Tom."""
    sim.state.npcs["tom"].location = "tavern"
    sim.controller.actions["mara"] = [
        Action(
            type="propose_gathering",
            location="tavern",
            when_day=0,
            when_time="afternoon",
            purpose="a feast",
        ),
        Action(type="talk_to", target="tom"),
    ]
    sim.controller.lines = [
        say("Come to my feast!", end=True, mentions_gathering="gath_1")
    ]
    run_ticks(sim, 2)
    return sim


def test_only_the_host_knows_at_first_then_word_spreads(planned):
    gathering = planned.state.gatherings["gath_1"]
    assert events_of(planned, "gathering_proposed")[0].payload["gathering"][
        "known_by"
    ] == ["mara"]
    assert gathering.known_by == ["mara", "tom"]
    heard = events_of(planned, "gathering_heard")[0]
    assert heard.actors == ["tom"]
    assert heard.payload["learned_from"] == "mara"


def test_known_gatherings_reach_every_prompt(planned):
    tom, greta = planned.state.npcs["tom"], planned.state.npcs["greta"]
    for style in ("full", "short"):
        decide = decide_context(planned.state, planned.settings, tom, [])
        assert "(gath_1) a feast" in render("decide", decide, style)[1].content
        reflect = reflect_context(planned.state, planned.settings, tom)
        assert "(gath_1) a feast" in render("reflect", reflect, style)[1].content
        stranger = decide_context(planned.state, planned.settings, greta, [])
        assert "gath_1" not in render("decide", stranger, style)[1].content


def test_attendance(planned):
    """Mara and Tom attend, Greta passes by, Aldric never comes."""
    planned.state.gatherings["gath_1"].known_by.append("aldric")
    run_ticks(planned, AFTERNOON - planned.tick)
    planned.state.npcs["greta"].location = "tavern"
    run_ticks(planned, 7)
    ended = events_of(planned, "gathering_ended")[0].payload
    attendees = {a["npc"]: a for a in ended["attendees"]}
    assert set(attendees) == {"mara", "tom", "greta"}
    assert attendees["tom"]["ticks_present"] == 6
    assert attendees["tom"]["knew_about_it"]
    assert not attendees["greta"]["knew_about_it"]
    assert ended["absent"] == ["aldric"]
    for npc in attendees:
        memories = planned.state.npcs[npc].memories.entries
        assert any(
            m.gathering_id == "gath_1" and "I was at" in m.content for m in memories
        )

    metrics = gathering_metrics(planned.events.events)
    assert metrics["proposed"] == metrics["held"] == 1
    assert metrics["attendance_rate"] == 0.5  # Tom came, Aldric did not
    assert metrics["accidental_attendees"] == 1
    assert metrics["by_origin"] == {"seeded": 0, "exposed": 0, "emergent": 1}


def test_gatherings_trigger_decisions(planned):
    planned.state.gatherings["gath_1"].known_by.append("aldric")  # at the guard post
    run_ticks(planned, 5)
    ticks = {
        npc: [
            c.clock.tick
            for c in planned.controller.decide_calls
            if c.card.id == npc and "gathering" in [t.type for t in c.triggers]
        ]
        for npc in ("tom", "aldric", "greta")
    }
    assert ticks == {"tom": [4, 6], "aldric": [4], "greta": []}


def test_evening_gathering_is_remembered_by_the_same_night(sim):
    sim.tick = 12
    sim.controller.actions["mara"] = [
        Action(
            type="propose_gathering",
            location="tavern",
            when_day=1,
            when_time="evening",
            purpose="songs",
        )
    ]
    run_ticks(sim, 31)  # up to the first tick of the second night
    context = [c for c in sim.controller.reflect_calls if c.card.id == "mara"][-1]
    assert any(
        "songs" in m.content and "I was at" in m.content for m in context.memories
    )
    assert context.gatherings == []


def test_duplicate_gathering_is_illegal(planned):
    gathering = planned.state.gatherings["gath_1"]
    planned.state.npcs["mara"].activity = None
    planned.controller.actions["mara"] = [
        Action(
            type="propose_gathering",
            location="tavern",
            when_day=0,
            when_time="afternoon",
            purpose="again",
        )
    ]
    run_ticks(planned, 1)
    action = [e for e in events_of(planned, "action") if e.actors == ["mara"]][-1]
    assert action.payload["reason"] == "duplicate_gathering"
    assert list(planned.state.gatherings.values()) == [gathering]


def test_arrival_is_relevant_when_a_gathering_is_involved(planned):
    aldric = planned.state.npcs["aldric"]  # affinity +1 towards mara and tom
    assert not is_relevant_arrival(planned, aldric, "mara")
    gathering = planned.state.gatherings["gath_1"]
    gathering.known_by.append("aldric")
    assert is_relevant_arrival(planned, aldric, "mara")  # the host
    assert not is_relevant_arrival(planned, aldric, "tom")
    gathering.status, aldric.location = "ongoing", "tavern"
    assert is_relevant_arrival(planned, aldric, "tom")


def test_confrontation(sim):
    for npc in ("tom", "greta", "aldric"):
        sim.state.npcs[npc].location = "tavern"
    sim.controller.actions["greta"] = [
        Action(type="confront", target="tom", purpose="the cheap iron")
    ]
    sim.controller.actions["mara"] = [Action(type="work", duration=8)]
    sim.controller.lines = [say("You cheat!"), say("Lies!", end=True)]
    run_ticks(sim, 1)
    started = events_of(sim, "conversation_started")[0].payload
    assert started["is_confrontation"] is True
    payload = events_of(sim, "confront_start")[0].payload
    assert payload["topic"] == "the cheap iron"
    assert payload["witnesses"] == ["aldric", "mara"]
    assert sim.controller.speak_calls[0].is_confrontation
    for style in ("full", "short"):
        text = render("speak", sim.controller.speak_calls[1], style)[1].content
        assert "tense confrontation, about this: the cheap iron" in text
    memory = [m for m in sim.state.npcs["mara"].memories.entries if m.importance == 8]
    assert [m.content for m in memory] == [
        "Greta confronted Tom about this: the cheap iron"
    ]
    assert confrontation_metrics(sim.events.events)["by_origin"]["emergent"] == 1
    run_ticks(sim, 1)
    assert "mara" in sim.controller.who_decided(1)

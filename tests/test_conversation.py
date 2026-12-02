"""Conversations: limits, memories, and who decides."""

import pytest
from conftest import contents, events_of, run_ticks, say, talk, work

from village.agents.prompts import render
from village.models.memory import DEFAULT_IMPORTANCE, NEWS_IMPORTANCE
from village.sim.speech import KNOWN_NEWS_IMPORTANCE, OWN_NAME_IMPORTANCE


@pytest.fixture
def talking(sim):
    """Mara will talk to Tom at tick 0."""
    sim.state.npcs["tom"].location = "tavern"
    sim.controller.actions["mara"] = [talk("tom", topic="the harvest")]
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


def test_only_the_first_line_of_the_initiator_sees_the_topic(talking):
    talking.controller.lines = [say("a"), say("b"), say("c", end=True)]
    run_ticks(talking, 1)
    topics = [context.topic for context in talking.controller.speak_calls]
    assert topics == ["the harvest", None, None]
    for style in ("full", "short"):
        prompts = [
            render("speak", context, style)[1].content
            for context in talking.controller.speak_calls
        ]
        assert "You came to talk about: the harvest" in prompts[0]
        assert "the harvest" not in prompts[1]
    started = events_of(talking, "conversation_started")[0].payload
    assert started["topic"] == "the harvest"


def test_bystanders_overhear_normal_speech(talking):
    talking.state.npcs["greta"].location = "tavern"
    talking.controller.lines = [say("The well is cursed.", end=True)]
    run_ticks(talking, 1)
    greta, tom = (talking.state.npcs[npc] for npc in ("greta", "tom"))
    (memory,) = (m for m in greta.memories.entries if m.kind == "overheard")
    assert memory.content == "Mara said to Tom: The well is cursed."
    (told,) = (m for m in tom.memories.entries if m.kind == "heard")
    assert memory.importance < told.importance
    payload = events_of(talking, "utterance")[0].payload
    assert payload["overheard_by"] == ["greta"] and payload["noticed_by"] == []
    assert payload["whisper"] is False
    assert not any("cursed" in text for text in contents(talking.state.npcs["edda"]))


def test_bystanders_only_notice_a_whisper(talking):
    talking.state.npcs["greta"].location = "tavern"
    talking.controller.lines = [say("The well is cursed.", end=True, whisper=True)]
    run_ticks(talking, 1)
    greta, tom, mara = (talking.state.npcs[npc] for npc in ("greta", "tom", "mara"))
    assert "Mara whispered something to Tom." in contents(greta)
    assert not any("cursed" in text for text in contents(greta))
    assert "Mara whispered to me: The well is cursed." in contents(tom)
    assert "I whispered to Tom: The well is cursed." in contents(mara)
    payload = events_of(talking, "utterance")[0].payload
    assert payload["whisper"] is True
    assert payload["overheard_by"] == [] and payload["noticed_by"] == ["greta"]


def _plant_fact(sim) -> str:
    """Mara knows a starting fact. Returns the id of her memory of it."""
    entry, _ = sim.state.npcs["mara"].memories.add(
        0, "background", "The well is cursed.", "background", seed_ids=["seed_1"]
    )
    return entry.id


@pytest.mark.parametrize("whisper", [False, True])
def test_a_whispered_fact_reaches_only_the_listener(talking, whisper):
    cited = _plant_fact(talking)
    talking.state.npcs["greta"].location = "tavern"
    line = say("Cursed!", end=True, whisper=whisper, because_memory_ids=[cited])
    talking.controller.lines = [line]
    run_ticks(talking, 1)
    tom = talking.state.npcs["tom"].memories.entries
    (memory,) = (m for m in tom if m.seed_ids)
    kind = "whispered" if whisper else "heard"
    assert (memory.kind, memory.importance) == (kind, NEWS_IMPORTANCE[kind])
    greta = talking.state.npcs["greta"].memories.entries
    if whisper:
        (noticed,) = (m for m in greta if m.seed_ids)
        assert "Cursed" not in noticed.content
    else:
        (memory,) = (m for m in greta if m.seed_ids)
        assert memory.importance == NEWS_IMPORTANCE["overheard"]
        assert memory.importance > DEFAULT_IMPORTANCE["overheard"]


def test_overhearing_a_known_fact_is_less_important(talking):
    cited = _plant_fact(talking)
    talking.state.npcs["greta"].memories.add(
        0, "heard", "Old version.", "x", seed_ids=["seed_1"]
    )
    talking.state.npcs["greta"].location = "tavern"
    line = say("Cursed!", end=True, because_memory_ids=[cited])
    talking.controller.lines = [line]
    run_ticks(talking, 1)
    entries = talking.state.npcs["greta"].memories.entries
    (memory,) = (m for m in entries if m.kind == "overheard")
    assert memory.seed_ids == ["seed_1"]
    assert memory.importance == KNOWN_NEWS_IMPORTANCE


def test_a_line_that_cites_nothing_carries_no_seed(talking):
    _plant_fact(talking)
    talking.controller.lines = [say("Cursed!", end=True)]
    run_ticks(talking, 1)
    entries = talking.state.npcs["tom"].memories.entries
    (memory,) = (m for m in entries if m.kind == "heard")
    assert memory.seed_ids == [] and memory.importance == DEFAULT_IMPORTANCE["heard"]


def test_citing_a_memory_that_was_not_shown_is_dropped(talking):
    talking.controller.lines = [say("Hm.", end=True, because_memory_ids=["m99"])]
    run_ticks(talking, 1)
    payload = events_of(talking, "utterance")[0].payload
    assert payload["because_memory_ids"] == [] and payload["seed_ids"] == []
    assert payload["dropped"] == {"unknown_memory": 1}


@pytest.mark.parametrize(
    "text, importance",
    [("Greta is a thief.", OWN_NAME_IMPORTANCE), ("Gretas are thieves.", 2)],
)
def test_overhearing_ones_own_name_is_important(talking, text, importance):
    talking.state.npcs["greta"].location = "tavern"
    talking.state.npcs["finn"].location = "tavern"
    talking.controller.lines = [say(text, end=True)]
    run_ticks(talking, 1)
    level = {}
    for npc in ("greta", "finn"):
        entries = talking.state.npcs[npc].memories.entries
        (memory,) = (m for m in entries if m.kind == "overheard")
        level[npc] = memory.importance
    assert level == {"greta": importance, "finn": 2}
    run_ticks(talking, 1)
    decided = talking.controller.who_decided(1)
    assert ("greta" in decided) == (importance >= 7) and "finn" not in decided


def test_being_told_about_oneself_is_not_overhearing(talking):
    talking.controller.lines = [say("Tom, you look tired.", end=True)]
    run_ticks(talking, 1)
    entries = talking.state.npcs["tom"].memories.entries
    (memory,) = (m for m in entries if m.kind == "heard")
    assert memory.importance == DEFAULT_IMPORTANCE["heard"]


def test_overheard_lines_carry_the_seeds_of_the_speaker(talking):
    """Otherwise an overheard invitation to a seeded party would look emergent."""
    cited = _plant_fact(talking)
    talking.state.npcs["greta"].location = "tavern"
    talking.controller.lines = [say("Cursed!", end=True, because_memory_ids=[cited])]
    run_ticks(talking, 1)
    entries = talking.state.npcs["greta"].memories.entries
    (memory,) = (m for m in entries if m.kind == "overheard")
    assert memory.seed_ids == ["seed_1"]


def test_a_noticed_whisper_carries_the_seeds_too(talking):
    cited = _plant_fact(talking)
    talking.state.npcs["greta"].location = "tavern"
    line = say("Cursed!", end=True, whisper=True, because_memory_ids=[cited])
    talking.controller.lines = [line]
    run_ticks(talking, 1)
    entries = talking.state.npcs["greta"].memories.entries
    (memory,) = (m for m in entries if "whispered something" in m.content)
    assert memory.seed_ids == ["seed_1"]
    assert memory.importance > DEFAULT_IMPORTANCE["overheard"]


def test_speakers_know_who_could_overhear(talking):
    talking.state.npcs["greta"].location = "tavern"
    run_ticks(talking, 1)
    for style in ("full", "short"):
        text = render("speak", talking.controller.speak_calls[0], style)[1].content
        assert "Also here: Greta" in text


def test_opinions_of_absent_people_are_always_in_the_prompts(talking):
    run_ticks(talking, 1)
    decide = next(c for c in talking.controller.decide_calls if c.card.id == "mara")
    speak = talking.controller.speak_calls[0]
    for style in ("full", "short"):
        for task, context in (("decide", decide), ("speak", speak)):
            text = render(task, context, style)[1].content
            assert "Greta, villager: affinity +3" in text
            assert "Edda" not in text  # neutral


def test_addressed_npc_keeps_its_activity(talking):
    """Tom is mid-activity when Mara addresses him: no decide call, no reset."""
    talking.controller.actions = {
        "tom": [work(6)],
        "mara": [work(1), talk("tom")],
    }
    run_ticks(talking, 2)
    assert talking.controller.who_decided(1) == ["mara"]
    assert talking.state.npcs["tom"].activity.end_tick == 6
    assert len(events_of(talking, "conversation_started")) == 1

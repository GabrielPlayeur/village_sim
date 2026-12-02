"""Conversations: limits, memories, and who decides."""

import pytest
from conftest import contents, events_of, run_ticks, say, talk, work

from village.agents.prompts import render
from village.models.memory import DEFAULT_IMPORTANCE, NEWS_IMPORTANCE
from village.sim.speech import OWN_NAME_IMPORTANCE


def _talk_memories(sim, npc):
    """Memories of words, without the idle tasks the test controller starts."""
    return [
        m for m in sim.state.npcs[npc].memories.entries if "dozing" not in m.content
    ]


@pytest.fixture
def talking(sim):
    """Mara will talk to Tom at tick 0."""
    sim.state.npcs["tom"].location = "tavern"
    sim.controller.actions["mara"] = [talk("tom", topic="the harvest")]
    return sim


def test_turn_limit(talking):
    talking.controller.lines = [say(f"line {i}") for i in range(10)]
    run_ticks(talking, 1)
    assert len(events_of(talking, "utterance")) == talking.settings.max_turns == 8
    assert events_of(talking, "conversation_ended")[0].payload["why"] == "turn_limit"
    speakers = [e.actors[0] for e in events_of(talking, "utterance")]
    assert speakers == ["mara", "tom"] * 4


def test_early_end(talking):
    talking.controller.lines = [say("Hello."), say("Not now.", end=True)]
    run_ticks(talking, 1)
    ended = events_of(talking, "conversation_ended")[0].payload
    assert ended["turns"] == 2
    assert ended["ended_by"] == "tom"


def test_both_sides_remember_the_whole_talk_once(talking):
    talking.controller.lines = [say("The well is cursed."), say("Nonsense.", end=True)]
    run_ticks(talking, 1)
    memories = {npc: _talk_memories(talking, npc) for npc in ("mara", "tom")}
    assert [m.content for m in memories["mara"]] == [
        (
            'I went to talk with Tom about the harvest. Me: "The well is cursed." '
            'Tom: "Nonsense."'
        )
    ]
    assert [(m.kind, m.content) for m in memories["tom"]] == [
        (
            "heard",
            'Mara came to talk with me. Mara: "The well is cursed." Me: "Nonsense."',
        )
    ]


def test_the_day_line_lists_who_one_talked_with(talking):
    from village.agents.prompts.sections import day_line

    talking.controller.lines = [say("Hello.", end=True)]
    run_ticks(talking, 1)
    assert day_line(talking.state.npcs["tom"].today) == (
        "Your day so far: 1h of rest. You talked with Mara (the harvest at 6:00)."
    )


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


def test_bystanders_forget_lines_that_tell_them_nothing(talking):
    talking.state.npcs["greta"].location = "tavern"
    talking.controller.lines = [say("The well is cursed.", end=True)]
    run_ticks(talking, 1)
    assert _talk_memories(talking, "greta") == []
    payload = events_of(talking, "utterance")[0].payload
    assert payload["overheard_by"] == ["greta"] and payload["noticed_by"] == []
    assert payload["whisper"] is False
    assert not any("cursed" in text for text in contents(talking.state.npcs["edda"]))


def test_bystanders_only_notice_a_whisper(talking):
    talking.state.npcs["greta"].location = "tavern"
    talking.controller.lines = [say("The well is cursed.", end=True, whisper=True)]
    run_ticks(talking, 1)
    greta = talking.state.npcs["greta"]
    assert "Mara whispered something to Tom." in contents(greta)
    assert not any("cursed" in text for text in contents(greta))
    (tom_memory,) = _talk_memories(talking, "tom")
    (mara_memory,) = _talk_memories(talking, "mara")
    assert 'Mara (whispering): "The well is cursed."' in tom_memory.content
    assert 'Me (whispering): "The well is cursed."' in mara_memory.content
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


def test_overhearing_a_known_fact_is_not_remembered(talking):
    cited = _plant_fact(talking)
    talking.state.npcs["greta"].memories.add(
        0, "heard", "Old version.", "x", seed_ids=["seed_1"]
    )
    talking.state.npcs["greta"].location = "tavern"
    line = say("Cursed!", end=True, because_memory_ids=[cited])
    talking.controller.lines = [line]
    run_ticks(talking, 1)
    entries = _talk_memories(talking, "greta")
    assert [m.content for m in entries] == ["Old version."]


def test_a_bystander_keeps_only_the_lines_new_to_them(talking):
    cited = _plant_fact(talking)
    talking.state.npcs["greta"].location = "tavern"
    talking.controller.lines = [
        say("Nice day."),
        say("Indeed."),
        say("Cursed!", end=True, because_memory_ids=[cited]),
    ]
    run_ticks(talking, 1)
    (memory,) = _talk_memories(talking, "greta")
    assert memory.content == 'I overheard Mara and Tom: Mara: "Cursed!"'
    assert (memory.kind, memory.source) == ("overheard", "mara")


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
    level = {
        npc: [m.importance for m in _talk_memories(talking, npc)]
        for npc in ("greta", "finn")
    }
    assert level == {"greta": [importance] if importance > 2 else [], "finn": []}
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


def _three_lines(talking, summary=None, cited=None, whisper=False):
    talking.state.npcs["greta"].location = "tavern"
    if summary is not None:
        talking.controller.summaries = [summary]
    because = [cited] if cited else []
    talking.controller.lines = [
        say("The well is cursed.", whisper=whisper, because_memory_ids=because),
        say("Who says so?"),
        say("Everybody.", end=True),
    ]
    run_ticks(talking, 1)


def test_participants_remember_a_summary_of_a_long_talk(talking):
    _three_lines(talking, summary="Mara told Tom the well was cursed; Tom doubted it.")
    (asked,) = talking.controller.summarize_calls
    assert [(line.speaker, line.text) for line in asked.lines] == [
        ("Mara", "The well is cursed."),
        ("Tom", "Who says so?"),
        ("Mara", "Everybody."),
    ]
    assert (asked.initiator.id, asked.target.id, asked.topic) == (
        "mara",
        "tom",
        "the harvest",
    )
    (mara,) = _talk_memories(talking, "mara")
    (tom,) = _talk_memories(talking, "tom")
    assert mara.content == (
        "I went to talk with Tom about the harvest. "
        "Mara told Tom the well was cursed; Tom doubted it."
    )
    assert tom.content == (
        "Mara came to talk with me. Mara told Tom the well was cursed; Tom doubted it."
    )
    ended = events_of(talking, "conversation_ended")[0].payload
    assert ended["summary"] == "Mara told Tom the well was cursed; Tom doubted it."
    assert ended["summary_call_id"] == "m1"


def test_seeds_come_from_the_lines_whatever_the_summary_says(talking):
    cited = _plant_fact(talking)
    _three_lines(talking, summary="They chatted.", cited=cited)
    (tom,) = _talk_memories(talking, "tom")
    assert tom.seed_ids == ["seed_1"] and tom.importance == NEWS_IMPORTANCE["heard"]


def test_bystanders_still_keep_the_words_they_caught(talking):
    cited = _plant_fact(talking)
    _three_lines(talking, summary="They chatted.", cited=cited)
    (greta,) = _talk_memories(talking, "greta")
    assert greta.content == 'I overheard Mara and Tom: Mara: "The well is cursed."'


def test_a_short_talk_is_kept_word_for_word_without_a_call(talking):
    talking.controller.lines = [say("Hello."), say("Bye.", end=True)]
    run_ticks(talking, 1)
    assert talking.controller.summarize_calls == []
    (mara,) = _talk_memories(talking, "mara")
    assert mara.content.endswith('Me: "Hello." Tom: "Bye."')


def test_a_failed_summary_falls_back_to_the_words(talking):
    _three_lines(talking, summary="")
    (mara,) = _talk_memories(talking, "mara")
    assert 'Me: "The well is cursed."' in mara.content


def test_the_summarize_prompt_marks_whispers_and_needs_no_card(talking):
    _three_lines(talking, whisper=True)
    (asked,) = talking.controller.summarize_calls
    system, user = (m.content for m in render("summarize", asked, "full"))
    assert "Mara (whispering): The well is cursed." in user
    assert "Mara came to talk with Tom about: the harvest" in user
    assert "(whispered)" in system and "Mara" not in system


def test_a_long_summary_is_cut_after_its_last_full_sentence():
    from village.sim.conversation import shorten

    text = "Mara told Tom about the well. " * 8  # 48 words
    assert shorten(text, limit=60) == text.strip()
    cut = shorten(text + "Tom then ranted on and on without end", limit=50)
    assert cut.endswith("about the well.") and len(cut.split()) <= 50
    assert shorten("one two three four", limit=2) == "one two..."


def test_a_bystander_keeps_at_most_two_lines_news_first(talking):
    cited = _plant_fact(talking)
    talking.state.npcs["greta"].location = "tavern"
    talking.controller.summaries = ["They talked."]
    talking.controller.lines = [
        say("Greta looks tired."),
        say("Greta again?"),
        say("Cursed!", because_memory_ids=[cited]),
        say("Greta, always Greta.", end=True),
    ]
    run_ticks(talking, 1)
    (memory,) = _talk_memories(talking, "greta")
    # The news, then the first line naming her; the other lines are not kept.
    assert memory.content == (
        'I overheard Mara and Tom: Mara: "Greta looks tired." Mara: "Cursed!"'
    )
    assert memory.importance == OWN_NAME_IMPORTANCE

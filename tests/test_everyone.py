"""Speaking to everyone here, where absent people were last seen, short topics, and
which seeds a memory keeps."""

import asyncio

from conftest import contents, events_of, run_ticks, say, talk

from village.agents.contexts import decide_context, speak_context
from village.agents.prompts import render
from village.agents.provenance import still_mentioned
from village.models.activity import Trigger
from village.models.content import Fact
from village.models.llm_io import Action
from village.sim.conversation import Meeting, run_conversations
from village.sim.perception import remember
from village.sim.speech import OWN_NAME_IMPORTANCE
from village.world.actions import check, legal_actions


def _at_tavern(sim, *npcs):
    for npc in npcs:
        sim.state.npcs[npc].location = "tavern"


def test_speaking_to_everyone_needs_two_listeners(sim):
    _at_tavern(sim, "tom")
    mara = sim.state.npcs["mara"]
    assert check(sim.state, mara, talk("everyone")) == "too_few_listeners"
    _at_tavern(sim, "greta")
    assert check(sim.state, mara, talk("everyone")) is None
    assert Action(type="talk_to", target="everyone") in legal_actions(sim.state, mara)


def test_everyone_here_hears_a_line_said_to_everyone(sim):
    _at_tavern(sim, "tom", "greta")
    sim.controller.actions["mara"] = [talk("everyone", "my confession")]
    sim.controller.lines = [say("I watered the ale.")]
    run_ticks(sim, 1)
    (context,) = sim.controller.speak_calls
    assert context.partner is None
    assert {p.id for p in context.audience} == {"tom", "greta"}
    user = render("speak", context, "full")[1].content
    assert "You speak aloud to everyone here: Tom" in user
    (line,) = events_of(sim, "utterance")
    assert line.payload["to_everyone"] and set(line.payload["heard_by"]) == {
        "tom",
        "greta",
    }
    heard = sim.state.npcs["tom"].memories.entries[-1]
    assert (heard.kind, heard.content) == (
        "heard",
        'Mara said to everyone at the Copper Kettle tavern: "I watered the ale."',
    )
    assert sim.state.npcs["mara"].today.talks[0].with_name == "everyone here"
    # Nobody could start a conversation with her during that hour.
    assert sim.state.talking_label("mara") == "speaking to everyone here"


def test_nothing_is_said_when_everyone_walked_away(sim):
    """Those who left after Mara chose to speak do not hear her; nobody left, no line."""
    run_conversations_now(sim, [Meeting("mara", "everyone", "my confession")])
    assert events_of(sim, "utterance") == []
    assert sim.controller.speak_calls == []
    assert contents(sim.state.npcs["mara"])[-1] == (
        "I wanted to speak to everyone, but they had all gone."
    )


def run_conversations_now(sim, meetings):
    asyncio.run(run_conversations(sim, meetings))


def test_absent_people_are_shown_where_they_were_last_seen(sim):
    _at_tavern(sim, "tom")
    run_ticks(sim, 1)
    sim.state.npcs["tom"].location = "farm"
    mara = sim.state.npcs["mara"]
    context = decide_context(sim.state, sim.settings, mara, [])
    tom = next(p for p in context.absent if p.id == "tom")
    assert tom.last_seen == "at the Copper Kettle tavern, 1h ago"
    user = render("decide", context, "full")[1].content
    assert "Last seen at the Copper Kettle tavern, 1h ago." in user


def test_people_here_are_not_said_to_be_last_seen_elsewhere(sim):
    """Speaking at the tavern, Mara sees Greta in front of her, not "last seen 1h ago"."""
    _at_tavern(sim, "tom", "greta")
    run_ticks(sim, 1)
    sim.state.tick += 1
    context = speak_context(
        sim.state,
        sim.settings,
        sim.state.npcs["mara"],
        sim.state.npcs["tom"],
        [],
        4,
        None,
    )
    greta = [p for p in context.others if p.id == "greta"]
    assert all(p.last_seen is None for p in greta)


def test_walkers_seen_leaving_are_known_to_be_on_their_way(sim):
    _at_tavern(sim, "tom")
    sim.controller.actions["tom"] = [Action(type="go_to", location="farm")]
    sim.state.npcs["tom"].pending_triggers.append(
        Trigger(type="important_memory", detail="Go.")
    )
    run_ticks(sim, 1)
    assert sim.state.npcs["mara"].last_seen["tom"] == ("farm", 0, True)


def test_long_topics_are_cut(sim):
    _at_tavern(sim, "tom")
    long = (
        "the ledger and the purse and the cart and the ford and the mill road at night"
    )
    sim.controller.actions["mara"] = [talk("tom", long)]
    run_ticks(sim, 1)
    (started,) = events_of(sim, "conversation_started")
    assert started.payload["topic"] == (
        "the ledger and the purse and the cart and the..."
    )


def test_overhearing_ones_name_does_not_interrupt(sim):
    assert OWN_NAME_IMPORTANCE < sim.settings.interrupt_importance


def test_a_memory_keeps_only_the_seeds_its_words_still_speak_of(sim):
    fact = "Hilda the guard takes silver from smugglers to look away at night."
    facts = {"seed_1": fact}
    assert still_mentioned(["seed_1"], "Hilda takes silver from smugglers.", facts) == [
        "seed_1"
    ]
    assert still_mentioned(["seed_1"], "Hilda went home at night.", facts) == []
    assert still_mentioned(["seed_9"], "Anything.", facts) == ["seed_9"]
    tom = sim.state.npcs["tom"]
    sim.config.scenario.facts = [Fact(text=fact, known_by=["tom"], seed_id="seed_1")]
    walk = remember(
        sim, tom, "observation", "Mara left for the farm.", "mara", seed_ids=["seed_1"]
    )
    assert walk.seed_ids == []


def test_a_line_said_to_everyone_interrupts_nobody(sim):
    """Even news: the whole room must not turn to the speaker at once."""
    sim.config.scenario.facts = [
        Fact(text="The well is poisoned.", known_by=["mara"], seed_id="seed_1")
    ]
    remember(
        sim,
        sim.state.npcs["mara"],
        "background",
        "The well is poisoned.",
        "x",
        seed_ids=["seed_1"],
    )
    _at_tavern(sim, "tom", "greta")
    sim.controller.actions["mara"] = [talk("everyone", "the well")]
    known = sim.state.npcs["mara"].memories.entries[-1].id
    sim.controller.lines = [say("The well is poisoned!", because_memory_ids=[known])]
    run_ticks(sim, 1)
    for npc in ("tom", "greta"):
        heard = sim.state.npcs[npc].memories.entries[-1]
        assert heard.seed_ids == ["seed_1"]
        assert heard.importance < sim.settings.interrupt_importance
        assert not sim.state.npcs[npc].pending_triggers


def test_speakers_at_one_place_take_turns(sim):
    """The second hears the first before speaking: a scene, not monologues."""
    _at_tavern(sim, "tom", "greta")
    sim.controller.lines = [say("I watered the ale."), say("Then you owe me.")]
    run_conversations_now(
        sim,
        [
            Meeting("mara", "everyone", "my confession"),
            Meeting("tom", "everyone", "the ale"),
        ],
    )
    first, second = sim.controller.speak_calls
    assert first.transcript == []
    assert [(line.speaker, line.text) for line in second.transcript] == [
        ("Mara", "I watered the ale.")
    ]
    user = render("speak", second, "full")[1].content
    assert "Just said aloud here, before you:\nMara: I watered the ale." in user
    assert len(events_of(sim, "utterance")) == 2

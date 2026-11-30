"""God interventions, rumors, and where things come from."""

import pytest
from conftest import events_of, run_ticks, say

from village.config import check_config
from village.models.content import Give, Inspire, Scenario, Whisper, WorldEvent
from village.models.llm_io import Action, IntentionUpdate, ReflectOutput
from village.models.provenance import bucket_of


def _at_start(kind, **fields):
    return kind(
        kind={
            Whisper: "whisper",
            Inspire: "inspire",
            WorldEvent: "event",
            Give: "give",
        }[kind],
        day=1,
        tick_of_day=0,
        seed_id="seed_1",
        **fields,
    )


def _whisper(sim, message="The well is poisoned."):
    sim.config.scenario.interventions = [
        _at_start(Whisper, target="mara", message=message)
    ]


def _talk(sim, *lines):
    """Mara talks to Tom."""
    sim.state.npcs["tom"].location = sim.state.npcs["mara"].location
    sim.controller.actions["mara"] = [Action(type="talk_to", target="tom")]
    sim.controller.lines = list(lines)


def test_seeds_are_numbered_by_the_scenario():
    scenario = Scenario(
        name="x",
        cast=["a"],
        interventions=[
            {
                "kind": "inspire",
                "day": 1,
                "tick_of_day": 0,
                "target": "a",
                "desire": "d",
            },
            {"kind": "give", "day": 1, "tick_of_day": 0, "target": "a", "item": "i"},
        ],
    )
    assert [i.seed_id for i in scenario.interventions] == ["seed_1", "seed_2"]


def test_interventions_are_checked_at_load(config):
    config.scenario.interventions = [_at_start(Inspire, target="king", desire="d")]
    with pytest.raises(ValueError, match="king"):
        check_config(config)


def test_whisper_creates_a_traceable_rumor(sim):
    _whisper(sim)
    run_ticks(sim, 1)
    rumor = sim.state.rumors.rumors["rumor_1"]
    assert rumor.original_text == "The well is poisoned."
    assert rumor.seed_id == "seed_1"
    memory = sim.state.npcs["mara"].memories.entries[0]
    assert (memory.kind, memory.source) == ("rumor", "a stranger")
    assert (memory.rumor_id, memory.seed_ids) == ("rumor_1", ["seed_1"])
    assert events_of(sim, "god_whisper")[0].payload["seed_id"] == "seed_1"
    learned = events_of(sim, "rumor_learned")[0].payload["version"]
    assert learned["learned_from"] == "a stranger"


def test_rumor_spreads_in_the_version_that_was_told(sim):
    _whisper(sim)
    _talk(sim, say("Someone foul did the well!", end=True, mentions_rumor="rumor_1"))
    run_ticks(sim, 1)
    (version,) = sim.state.rumors.known_by("tom")
    assert version.text == "Someone foul did the well!"
    assert (version.learned_from, version.tick) == ("mara", 0)
    memory = sim.state.npcs["tom"].memories.entries[-1]
    assert (memory.kind, memory.seed_ids) == ("rumor", ["seed_1"])


def test_hearing_a_rumor_again_keeps_the_first_version(sim):
    _whisper(sim)
    _talk(
        sim,
        say("First.", mentions_rumor="rumor_1"),
        say("Second.", mentions_rumor="rumor_1", end=True),
    )
    run_ticks(sim, 1)
    assert sim.state.rumors.known_by("mara")[0].text == "The well is poisoned."
    assert len(events_of(sim, "rumor_learned")) == 2
    assert sim.state.npcs["mara"].memories.entries[-1].kind == "heard"


def test_unknown_mentions_are_dropped_and_counted(sim):
    _talk(
        sim, say("Hm.", end=True, mentions_rumor="rumor_9", mentions_gathering="gath_9")
    )
    run_ticks(sim, 1)
    payload = events_of(sim, "utterance")[0].payload
    assert payload["mentions_rumor"] is None and payload["mentions_gathering"] is None
    assert payload["dropped"] == {"unknown_rumor": 1, "unknown_gathering": 1}


def test_event_moves_items_and_reaches_absent_witnesses(sim):
    sim.config.scenario.interventions = [
        _at_start(
            WorldEvent,
            location="well",
            description="The ring is in the well!",
            witnesses=["greta"],
            add_items=["silver_ring"],
        )
    ]
    run_ticks(sim, 1)
    assert "silver_ring" in sim.state.location_items["well"]
    assert "silver_ring" not in sim.state.npcs["tom"].inventory
    contents = {
        npc.id: [m.content for m in npc.memories.entries]
        for npc in sim.state.npcs.values()
    }
    assert "The ring is in the well!" in contents["greta"]
    assert "The ring is in the well!" not in contents["mara"]


def test_give_moves_the_item(sim):
    sim.config.scenario.interventions = [
        _at_start(Give, target="aldric", item="silver_ring")
    ]
    run_ticks(sim, 1)
    assert "silver_ring" in sim.state.npcs["aldric"].inventory
    assert "silver_ring" not in sim.state.npcs["tom"].inventory


@pytest.mark.parametrize(
    "seeds, exposed, bucket",
    [(["a"], ["b"], "seeded"), ([], ["b"], "exposed"), ([], [], "emergent")],
)
def test_buckets(seeds, exposed, bucket):
    assert bucket_of(seeds, exposed) == bucket


def _inspire(sim):
    sim.config.scenario.interventions = [
        _at_start(Inspire, target="mara", desire="You want to throw a party.")
    ]


def _party(intention_id=None):
    return Action(
        type="propose_gathering",
        location="inn",
        when_day=0,
        when_time="evening",
        purpose="a party",
        intention_id=intention_id,
    )


def test_seed_propagates_from_inspire_to_a_gathering_on_day_one(sim):
    _inspire(sim)
    sim.controller.actions["mara"] = [_party("int_mara_1_1")]
    run_ticks(sim, 1)
    (intention,) = sim.state.npcs["mara"].active_intentions
    assert (intention.origin, intention.seed_ids) == ("inspired", ["seed_1"])
    gathering = sim.state.gatherings["gath_1"]
    assert gathering.seed_ids == ["seed_1"]
    assert gathering.host_intention_id == "int_mara_1_1"


def test_seeded_trigger_counts_without_any_citation(sim):
    _inspire(sim)
    sim.controller.actions["mara"] = [_party(intention_id=None)]
    run_ticks(sim, 1)
    assert sim.state.gatherings["gath_1"].seed_ids == ["seed_1"]


def test_uncited_seed_in_the_prompt_is_exposure(sim):
    _inspire(sim)
    # Tick 0 consumes the trigger; at tick 1 the desire is only visible.
    sim.controller.actions["mara"] = [Action(type="rest", duration=1), _party()]
    run_ticks(sim, 2)
    gathering = sim.state.gatherings["gath_1"]
    assert (gathering.seed_ids, gathering.exposed_seed_ids) == ([], ["seed_1"])


def test_without_seeds_everything_is_emergent(sim):
    sim.controller.actions["mara"] = [_party()]
    run_ticks(sim, 1)
    gathering = sim.state.gatherings["gath_1"]
    assert (gathering.seed_ids, gathering.exposed_seed_ids) == ([], [])


@pytest.mark.parametrize("cites, bucket", [(True, "seeded"), (False, "exposed")])
def test_reflected_intentions_follow_citations(sim, cites, bucket):
    _whisper(sim)
    memories = ["m1"] if cites else []  # m1 is the whisper
    update = IntentionUpdate(text="Warn all", because_memory_ids=memories)
    sim.controller.reflections["mara"] = ReflectOutput(
        opinions=[], intentions=[update], plan=[]
    )
    run_ticks(sim, 19)
    (intention,) = sim.state.npcs["mara"].active_intentions
    assert bucket_of(intention.seed_ids, intention.exposed_seed_ids) == bucket


def test_continued_intentions_keep_their_seeds(sim):
    _inspire(sim)
    update = IntentionUpdate(
        text="Throw it soon", continues="int_mara_1_1", because_memory_ids=[]
    )
    sim.controller.reflections["mara"] = ReflectOutput(
        opinions=[], intentions=[update], plan=[]
    )
    run_ticks(sim, 19)
    (intention,) = sim.state.npcs["mara"].active_intentions
    assert intention.id == "int_mara_1_1"
    assert intention.seed_ids == ["seed_1"]


def test_only_the_initiator_of_a_seeded_talk_passes_the_seed_on(sim):
    _inspire(sim)
    _talk(sim, say("Come by some day."), say("Maybe.", end=True))
    run_ticks(sim, 1)
    tom = sim.state.npcs["tom"].memories.entries
    mara = sim.state.npcs["mara"].memories.entries
    heard = {m.content: m.seed_ids for m in tom + mara if m.kind == "heard"}
    assert heard == {
        "Mara told me: Come by some day.": ["seed_1"],
        "Tom told me: Maybe.": [],
    }


def test_seed_passes_through_a_gathering_trigger(sim):
    """A guest who acts because a seeded gathering starts is part of the story."""
    _inspire(sim)
    sim.state.npcs["tom"].location = "inn"
    sim.controller.actions["mara"] = [_party("int_mara_1_1")]
    run_ticks(sim, 1)
    sim.state.gatherings["gath_1"].known_by.append("tom")
    run_ticks(sim, 10)  # the warning comes two ticks before the evening (tick 10)
    warned = [e for e in events_of(sim, "action") if e.actors == ["tom"]][-1]
    assert warned.tick == 10
    assert [t["type"] for t in warned.payload["triggers"]] == ["gathering"]
    assert warned.payload["seed_ids"] == ["seed_1"]


@pytest.mark.parametrize("cites, carried", [(True, ["seed_1"]), (False, [])])
def test_routine_actions_carry_seeds_only_through_an_intention(sim, cites, carried):
    _inspire(sim)
    sim.state.npcs["tom"].location = "inn"
    intention = "int_mara_1_1" if cites else None
    sim.controller.actions["mara"] = [
        Action(type="work", duration=2, intention_id=intention)
    ]
    run_ticks(sim, 1)
    action = next(e for e in events_of(sim, "action") if e.actors == ["mara"])
    assert action.payload["seed_ids"] == ["seed_1"]  # the trigger is still logged
    (own,) = (
        m for m in sim.state.npcs["mara"].memories.entries if m.kind == "own_action"
    )
    (seen,) = (
        m
        for m in sim.state.npcs["tom"].memories.entries
        if m.content.startswith("Mara is at work")
    )
    assert own.seed_ids == seen.seed_ids == carried


def test_a_gift_still_carries_the_seed_of_its_trigger(sim):
    _inspire(sim)
    sim.state.npcs["tom"].location = "inn"
    sim.controller.actions["mara"] = [
        Action(type="give_item", item="ale_cask", target="tom")
    ]
    run_ticks(sim, 1)
    entries = sim.state.npcs["tom"].memories.entries
    memory = next(m for m in entries if m.content.startswith("Mara gave"))
    assert memory.seed_ids == ["seed_1"]

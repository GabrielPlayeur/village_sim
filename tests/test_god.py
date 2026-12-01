"""God interventions, rumors, and where things come from."""

import pytest
from conftest import events_of, run_ticks, say, talk, work

from village.config import check_config
from village.models.content import Inspire, Scenario, Whisper, WorldEvent
from village.models.llm_io import Action, IntentionUpdate, ReflectOutput
from village.models.provenance import bucket_of
from village.sim.perception import remember


def _at_start(kind, **fields):
    return kind(
        kind={
            Whisper: "whisper",
            Inspire: "inspire",
            WorldEvent: "event",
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
    sim.controller.actions["mara"] = [talk("tom")]
    sim.controller.lines = list(lines)


def test_seeds_are_numbered_by_the_scenario():
    scenario = Scenario(
        name="x",
        interventions=[
            {
                "kind": "inspire",
                "day": 1,
                "tick_of_day": 0,
                "target": "a",
                "desire": "d",
            },
            {"kind": "event", "day": 1, "tick_of_day": 0, "description": "d"},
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
    assert (learned["learned_from"], learned["via"]) == ("a stranger", "god")


def test_rumor_spreads_in_the_version_that_was_told(sim):
    _whisper(sim)
    _talk(sim, say("Someone foul did the well!", end=True, mentions_rumor="rumor_1"))
    run_ticks(sim, 1)
    (version,) = sim.state.rumors.known_by("tom")
    assert version.text == "Someone foul did the well!"
    assert (version.learned_from, version.via, version.tick) == ("mara", "told", 0)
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
    _talk(sim, say("Hm.", end=True, mentions_rumor="rumor_9"))
    run_ticks(sim, 1)
    payload = events_of(sim, "utterance")[0].payload
    assert payload["mentions_rumor"] is None
    assert payload["dropped"] == {"unknown_rumor": 1}


def test_event_reaches_people_there_and_absent_witnesses(sim):
    sim.config.scenario.interventions = [
        _at_start(
            WorldEvent,
            location="house_1",
            description="The roof fell in!",
            witnesses=["greta"],
        )
    ]
    run_ticks(sim, 1)
    told = {
        npc.id
        for npc in sim.state.npcs.values()
        if "The roof fell in!" in [m.content for m in npc.memories.entries]
    }
    assert told == {"tom", "greta"}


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


def _mara_action(sim):
    return [e for e in events_of(sim, "action") if e.actors[0] == "mara"][-1].payload


def test_seed_propagates_from_inspire_to_an_action_on_day_one(sim):
    _inspire(sim)
    sim.controller.actions["mara"] = [work(2, intention_id="int_mara_1_1")]
    run_ticks(sim, 1)
    (intention,) = sim.state.npcs["mara"].active_intentions
    assert (intention.origin, intention.seed_ids) == ("inspired", ["seed_1"])
    assert _mara_action(sim)["seed_ids"] == ["seed_1"]


def test_seeded_trigger_counts_without_any_citation(sim):
    _inspire(sim)
    run_ticks(sim, 1)
    assert _mara_action(sim)["seed_ids"] == ["seed_1"]


def test_uncited_seed_in_the_prompt_is_exposure(sim):
    _inspire(sim)
    # Tick 0 consumes the trigger; at tick 1 the desire is only visible.
    sim.controller.actions["mara"] = [work(1), work(1)]
    run_ticks(sim, 2)
    action = _mara_action(sim)
    assert (action["seed_ids"], action["exposed_seed_ids"]) == ([], ["seed_1"])


def test_without_seeds_everything_is_emergent(sim):
    run_ticks(sim, 1)
    action = _mara_action(sim)
    assert (action["seed_ids"], action["exposed_seed_ids"]) == ([], [])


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


@pytest.mark.parametrize("cites, carried", [(True, ["seed_1"]), (False, [])])
def test_tasks_carry_seeds_only_through_an_intention(sim, cites, carried):
    _inspire(sim)
    sim.state.npcs["tom"].location = "tavern"
    intention = "int_mara_1_1" if cites else None
    sim.controller.actions["mara"] = [
        work(2, text="cleaning", intention_id=intention),
        Action(type="go_to", location="farm"),
    ]
    sim.controller.actions["greta"] = [
        work(1),
        Action(type="go_to", location="tavern"),
    ]
    run_ticks(sim, 3)
    actions = [e.payload for e in events_of(sim, "action") if e.actors == ["mara"]]
    assert actions[0]["seed_ids"] == ["seed_1"]  # the trigger is still logged
    for npc, start in (
        ("tom", "Mara is cleaning"),  # there from the start
        ("greta", "Mara is cleaning"),  # a latecomer
        ("mara", "I finished cleaning"),
    ):
        entries = sim.state.npcs[npc].memories.entries
        (memory,) = (m for m in entries if m.content.startswith(start))
        assert memory.seed_ids == carried


def test_a_repeated_memory_gathers_the_seeds_of_each_occurrence(sim):
    tom = sim.state.npcs["tom"]
    remember(sim, tom, "observation", "Mara is singing.", "mara")
    remember(sim, tom, "observation", "Mara is singing.", "mara", seed_ids=["seed_1"])
    (memory,) = tom.memories.entries
    assert memory.seed_ids == ["seed_1"]

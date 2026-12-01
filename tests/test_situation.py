"""The starting situation, rumors, and where things come from."""

import pytest
from conftest import contents, events_of, run_ticks, say, talk, work

from village.agents.contexts import decide_context, reflect_context, speak_context
from village.agents.prompts import render
from village.agents.reflection import new_intention
from village.config import check_config
from village.models.content import Fact, Scenario
from village.models.llm_io import Action, IntentionUpdate, ReflectOutput
from village.models.memory import DEFAULT_IMPORTANCE
from village.models.provenance import Provenance, bucket_of
from village.sim.perception import remember
from village.sim.situation import give_facts


def _fact(sim, text="The well is poisoned.", known_by=("mara",)):
    """A starting fact, already given to the people who know it."""
    fact = Fact(text=text, known_by=list(known_by), seed_id="seed_1")
    sim.config.scenario.facts = [fact]
    give_facts(sim)


def _plan_a_party(sim):
    """Mara holds a seeded intention, and a seeded memory triggers her first decision."""
    mara = sim.state.npcs["mara"]
    remember(
        sim, mara, "observation", "Let us have a party!", "x", 9, seed_ids=["seed_1"]
    )
    new_intention(mara, "Throw a party", 1, Provenance(seed_ids=["seed_1"]))


def _talk(sim, *lines):
    """Mara talks to Tom."""
    sim.state.npcs["tom"].location = sim.state.npcs["mara"].location
    sim.controller.actions["mara"] = [talk("tom")]
    sim.controller.lines = list(lines)


def test_seeds_are_numbered_by_the_scenario():
    facts = [{"text": "t", "known_by": ["a"]}, {"text": "u", "known_by": ["b"]}]
    scenario = Scenario(name="x", facts=facts)
    assert [fact.seed_id for fact in scenario.facts] == ["seed_1", "seed_2"]


def test_facts_need_people_who_exist(config):
    config.scenario.facts = [Fact(text="t", known_by=["king"])]
    with pytest.raises(ValueError, match="king"):
        check_config(config)
    with pytest.raises(ValueError):
        Fact(text="t", known_by=[])


def test_a_fact_is_a_memory_and_a_traceable_rumor(sim):
    _fact(sim, known_by=["mara", "tom"])
    rumor = sim.state.rumors.rumors["rumor_1"]
    assert (rumor.original_text, rumor.seed_id) == ("The well is poisoned.", "seed_1")
    for npc in sim.state.npcs.values():
        if npc.id not in ("mara", "tom"):
            assert contents(npc) == []
            continue
        (memory,) = npc.memories.entries
        assert (memory.kind, memory.source) == ("background", "background")
        assert (memory.rumor_id, memory.seed_ids) == ("rumor_1", ["seed_1"])
        assert memory.importance == DEFAULT_IMPORTANCE["background"]
    (given,) = events_of(sim, "fact_given")
    assert (given.actors, given.payload["seed_id"]) == (["mara", "tom"], "seed_1")
    learned = [e.payload["version"] for e in events_of(sim, "rumor_learned")]
    assert [(v["holder"], v["via"]) for v in learned] == [
        ("mara", "start"),
        ("tom", "start"),
    ]


def test_a_fact_does_not_trigger_the_first_decision(sim):
    _fact(sim)
    run_ticks(sim, 1)
    assert _mara_action(sim)["seed_ids"] == []
    assert _mara_action(sim)["exposed_seed_ids"] == ["seed_1"]


def test_the_situation_is_in_every_prompt(sim):
    sim.state.situation = "The bridge is closed."
    mara, tom = sim.state.npcs["mara"], sim.state.npcs["tom"]
    contexts = {
        "decide": decide_context(sim.state, sim.settings, mara, []),
        "speak": speak_context(sim.state, sim.settings, mara, tom, [], 4, "x"),
        "reflect": reflect_context(sim.state, sim.settings, mara),
    }
    for task, context in contexts.items():
        for style in ("full", "short"):
            system = render(task, context, style)[0].content
            assert "What everybody knows: The bridge is closed." in system
            bare = context.model_copy(update={"situation": ""})
            assert "everybody knows" not in render(task, bare, style)[0].content


def test_rumor_spreads_in_the_version_that_was_told(sim):
    _fact(sim)
    _talk(sim, say("Someone foul did the well!", end=True, mentions_rumor="rumor_1"))
    run_ticks(sim, 1)
    (version,) = sim.state.rumors.known_by("tom")
    assert version.text == "Someone foul did the well!"
    assert (version.learned_from, version.via, version.tick) == ("mara", "told", 0)
    memory = sim.state.npcs["tom"].memories.entries[-1]
    assert (memory.kind, memory.seed_ids) == ("rumor", ["seed_1"])


def test_hearing_a_rumor_again_keeps_the_first_version(sim):
    _fact(sim)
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


@pytest.mark.parametrize(
    "seeds, exposed, bucket",
    [(["a"], ["b"], "seeded"), ([], ["b"], "exposed"), ([], [], "emergent")],
)
def test_buckets(seeds, exposed, bucket):
    assert bucket_of(seeds, exposed) == bucket


def _mara_action(sim):
    return [e for e in events_of(sim, "action") if e.actors[0] == "mara"][-1].payload


def test_seed_propagates_from_an_intention_to_an_action(sim):
    _plan_a_party(sim)
    sim.controller.actions["mara"] = [work(2, intention_id="int_mara_1_1")]
    run_ticks(sim, 1)
    assert _mara_action(sim)["seed_ids"] == ["seed_1"]


def test_seeded_trigger_counts_without_any_citation(sim):
    _plan_a_party(sim)
    run_ticks(sim, 1)
    assert _mara_action(sim)["seed_ids"] == ["seed_1"]


def test_uncited_seed_in_the_prompt_is_exposure(sim):
    _plan_a_party(sim)
    # Tick 0 consumes the trigger; at tick 1 the memory is only visible.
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
    _fact(sim)
    memories = ["m1"] if cites else []  # m1 is the fact
    update = IntentionUpdate(text="Warn all", because_memory_ids=memories)
    sim.controller.reflections["mara"] = ReflectOutput(
        opinions=[], intentions=[update], plan=[]
    )
    run_ticks(sim, 19)
    (intention,) = sim.state.npcs["mara"].active_intentions
    assert bucket_of(intention.seed_ids, intention.exposed_seed_ids) == bucket


def test_continued_intentions_keep_their_seeds(sim):
    _plan_a_party(sim)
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
    _plan_a_party(sim)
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
    _plan_a_party(sim)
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

"""The shipped characters, scenarios and villages, and the checks made at load."""

import shutil

import pytest
import yaml
from conftest import CONFIG, SMOKE, TEST_VILLAGE, events_of, run_ticks

from village.agents.contexts import decide_context
from village.agents.prompts import render
from village.config import load_config
from village.library import load_library

SCENARIOS = CONFIG / "scenarios"
STORIES = ["baseline", "rumor", "party", "conflict"]


@pytest.fixture
def copy(tmp_path):
    """A copy of the config folder that a test may break."""
    return shutil.copytree(CONFIG, tmp_path / "config")


def _edit(path, **changes):
    path.write_text(yaml.safe_dump(yaml.safe_load(path.read_text()) | changes))


def test_shipped_scenarios():
    names = {path.stem for path in SCENARIOS.glob("*.yaml")}
    assert names == {*STORIES, "smoke", "missing_coin"}


@pytest.mark.parametrize("name", STORIES)
def test_stories_run_five_days_in_the_default_village(name):
    config = load_config(SCENARIOS / f"{name}.yaml")
    assert config.scenario.name == name
    assert config.scenario.days == 5
    assert len(config.characters) == 8
    for part in (config.scenario.situation, config.scenario.facts):
        assert bool(part) == (name != "baseline")


def test_backstories_never_name_other_characters():
    """Casts vary, so anybody named in a card might not exist."""
    pool = load_library(CONFIG).pool.values()
    for card in pool:
        text = " ".join([card.backstory, card.secret or "", *card.goals])
        assert text.count(".") <= 5
        assert card.backstory.count(".") <= 3
        assert not [o.name for o in pool if o.name in text.split()]


def test_cards_must_use_known_traits_and_roles(copy):
    path = copy / "characters" / "pool" / "tom.yaml"
    _edit(path, traits=["proud", "grumpy"])
    with pytest.raises(ValueError, match="grumpy"):
        load_library(copy)
    _edit(path, traits=["proud", "shy"], role="wizard")
    with pytest.raises(ValueError, match="wizard"):
        load_library(copy)


@pytest.mark.parametrize("traits", [["proud"], ["proud", "proud"]])
def test_cards_need_two_or_three_distinct_traits(copy, traits):
    _edit(copy / "characters" / "pool" / "tom.yaml", traits=traits)
    with pytest.raises(ValueError):
        load_library(copy)


def test_where_people_live(sim):
    homes = {npc.id: npc.home for npc in sim.state.npcs.values()}
    assert homes == {
        "aldric": "guard_post",
        "edda": "farm",
        "mara": "tavern",
        "bram": "bakery",
        "pip": "bakery",
        "tom": "house_1",
        "greta": "house_2",
        "finn": "house_3",
    }
    assert {n.id: n.location for n in sim.state.npcs.values()} == homes


def test_night_everybody_goes_where_they_sleep(sim):
    homes = {npc.id: npc.home for npc in sim.state.npcs.values()}
    for npc in sim.state.npcs.values():
        npc.location = "farm"
    sim.tick = 18
    run_ticks(sim, 1)
    assert sim.state.npcs["edda"].is_asleep
    assert sim.state.npcs["tom"].location == "tavern"
    run_ticks(sim, 2)
    assert {npc.id: npc.location for npc in sim.state.npcs.values()} == homes
    assert len(events_of(sim, "sleep_started")) == 8


def test_houses_are_named_after_their_owner(sim):
    tom, mara = sim.state.npcs["tom"], sim.state.npcs["mara"]
    for style in ("full", "short"):
        context = decide_context(sim.state, sim.settings, tom, [])
        text = render("decide", context, style)[1].content
        assert "You are at Tom's house (house_1)" in text
        assert "Your workplace: none. You sleep at: Tom's house (house_1)" in text
        context = decide_context(sim.state, sim.settings, mara, [])
        assert "Greta's house (house_2)" in render("decide", context, style)[1].content


def test_facts_point_at_slots():
    scenario = load_config(SMOKE, TEST_VILLAGE).scenario
    bribes, feast = scenario.facts
    assert bribes.known_by == ["mara"]
    assert bribes.text == "Aldric takes bribes from smugglers."
    assert feast.known_by == ["tom"]


def test_the_situation_may_name_slots(copy):
    path = copy / "scenarios" / "smoke.yaml"
    _edit(path, situation="{guard} is ill.")
    assert load_config(path, TEST_VILLAGE).scenario.situation == "Aldric is ill."


@pytest.mark.parametrize(
    "changes",
    [
        {"facts": [{"text": "t", "known_by": ["wizard"]}]},
        {"facts": [{"text": "meet {wizard}", "known_by": ["guard"]}]},
        {"situation": "{wizard} is ill."},
    ],
)
def test_unknown_slots_are_rejected(copy, changes):
    path = copy / "scenarios" / "smoke.yaml"
    _edit(path, **changes)
    with pytest.raises(ValueError, match="wizard"):
        load_config(path)


def test_scenarios_use_absolute_dates():
    """The situation is shown every day: "yesterday" would soon be wrong."""
    for path in SCENARIOS.glob("*.yaml"):
        text = path.read_text().lower()
        assert not [w for w in ("yesterday", "tomorrow", "last night") if w in text]


def test_a_scenario_without_village_needs_one():
    with pytest.raises(ValueError, match="needs a village"):
        load_config(SCENARIOS / "missing_coin.yaml")


def test_held_out_scenarios_need_a_test_village():
    with pytest.raises(ValueError, match="held out"):
        load_config(SCENARIOS / "missing_coin.yaml", TEST_VILLAGE)


def _village(tmp_path, change):
    data = yaml.safe_load(TEST_VILLAGE.read_text())
    change(data)
    path = tmp_path / "village.yaml"
    path.write_text(yaml.safe_dump(data))
    return path


def _guard(village, npc):
    village["residents"][0]["character"] = npc
    village["relationships"] = {}


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda v: v["residents"][0].update(character="bram"), "duplicate resident"),
        (lambda v: v["residents"].pop(), "villager_3"),
        (lambda v: _guard(v, "isolde"), "isolde is a villager"),
        (lambda v: v["residents"][5].update(house=None), "house of tom"),
        (lambda v: v["residents"][5].update(house="house_2"), "duplicate house"),
        (lambda v: v["residents"][0].update(house="house_1"), "no house"),
        (
            lambda v: v["relationships"]["mara"].update(
                king={"affinity": 1, "note": "x"}
            ),
            "king",
        ),
    ],
)
def test_broken_villages_are_rejected(tmp_path, change, message):
    with pytest.raises(ValueError, match=message):
        load_config(SMOKE, _village(tmp_path, change))


def test_held_out_characters_are_refused_in_training_villages(copy):
    _edit(copy / "splits.yaml", held_out_characters=["aldric"])
    with pytest.raises(ValueError, match="held-out characters.*aldric"):
        load_config(SMOKE, TEST_VILLAGE, copy)

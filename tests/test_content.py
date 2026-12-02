"""The shipped events and lores, and the checks made when an event is loaded."""

import shutil

import pytest
import yaml
from conftest import CONFIG, TEST_EVENT, events_of, run_ticks

from village.agents.contexts import decide_context
from village.agents.prompts import render
from village.config import load_config
from village.library import load_library

EVENTS = CONFIG / "events"


@pytest.fixture
def copy(tmp_path):
    """A copy of the config folder that a test may break."""
    return shutil.copytree(CONFIG, tmp_path / "config")


def _edit(path, **changes):
    path.write_text(yaml.safe_dump(yaml.safe_load(path.read_text()) | changes))


def _event(tmp_path, change):
    """A broken copy of the test event."""
    data = yaml.safe_load(TEST_EVENT.read_text())
    change(data)
    path = tmp_path / "event.yaml"
    path.write_text(yaml.safe_dump(data))
    return path


@pytest.mark.parametrize("path", sorted(EVENTS.glob("*.yaml")), ids=lambda p: p.stem)
def test_shipped_events_are_ready_to_run(path):
    config = load_config(path)
    assert config.scenario.name == path.stem
    assert len(config.characters) == 8


def test_lores_use_absolute_dates():
    """The situation is shown every day: "yesterday" would soon be wrong."""
    text = (CONFIG / "lores.yaml").read_text().lower()
    assert not [w for w in ("yesterday", "tomorrow", "last night") if w in text]


def test_lores_are_checked(copy):
    lores = yaml.safe_load((copy / "lores.yaml").read_text())
    lores[0]["situation"] = "{wizard} is ill."
    (copy / "lores.yaml").write_text(yaml.safe_dump(lores))
    with pytest.raises(ValueError, match="wizard"):
        load_library(copy)


def test_unknown_traits_and_roles_are_rejected(tmp_path):
    def trait(event):
        event["characters"][7]["traits"] = ["proud", "wizardly"]

    with pytest.raises(ValueError, match="wizardly"):
        load_config(_event(tmp_path, trait), CONFIG)


@pytest.mark.parametrize("traits", [["proud"], ["proud", "proud"]])
def test_cards_need_two_or_three_distinct_traits(tmp_path, traits):
    def change(event):
        event["characters"][7]["traits"] = traits

    with pytest.raises(ValueError):
        load_config(_event(tmp_path, change), CONFIG)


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
        system, user = (m.content for m in render("decide", context, style))
        assert "You are at Tom's house (house_1)" in user
        assert "Your workplace: none. You sleep at: Tom's house (house_1)" in system
        context = decide_context(sim.state, sim.settings, mara, [])
        assert "Greta's house (house_2)" in render("decide", context, style)[0].content


def test_facts_name_people():
    scenario = load_config(TEST_EVENT).scenario
    bribes, feast = scenario.facts
    assert bribes.known_by == ["mara"]
    assert bribes.text == "Aldric takes bribes from smugglers."
    assert feast.known_by == ["tom"]
    assert [fact.seed_id for fact in scenario.facts] == ["seed_1", "seed_2"]


def test_drafts_are_refused_unless_allowed(tmp_path):
    def draft(event):
        event["characters"][0]["backstory"] = "TODO"
        event["relationships"]["mara"]["tom"]["note"] = "TODO (hint: x)"

    path = _event(tmp_path, draft)
    with pytest.raises(ValueError, match="draft: 2 TODO"):
        load_config(path, CONFIG)
    assert load_config(path, CONFIG, allow_draft=True).characters[0].backstory == "TODO"


def test_held_out_lores_need_a_test_event(tmp_path):
    path = _event(tmp_path, lambda e: e.update(lore="missing_coin"))
    with pytest.raises(ValueError, match="held out"):
        load_config(path, CONFIG)
    path = _event(tmp_path, lambda e: e.update(lore="missing_coin", split="test"))
    assert load_config(path, CONFIG).village.split == "test"


def _guard(event, role):
    event["characters"][0]["role"] = role


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda e: e["characters"][0].update(id="bram"), "duplicate character"),
        (
            lambda e: e["characters"][1].update(name="Aldric"),
            "duplicate character name",
        ),
        (lambda e: e["characters"].pop(), "villager_3"),
        (lambda e: _guard(e, "villager"), "aldric is a villager"),
        (lambda e: e["characters"][5].update(house=None), "house of tom"),
        (lambda e: e["characters"][5].update(house="house_2"), "duplicate house"),
        (
            lambda e: e["characters"][0].update(house="house_1"),
            "sleeps at the workplace",
        ),
        (
            lambda e: e["relationships"]["mara"].update(
                king={"affinity": 1, "note": "x"}
            ),
            "king",
        ),
        (lambda e: e["facts"][0].update(known_by=["king"]), "king"),
    ],
)
def test_broken_events_are_rejected(tmp_path, change, message):
    with pytest.raises(ValueError, match=message):
        load_config(_event(tmp_path, change), CONFIG)


def test_the_config_folder_is_found_above_the_event(copy):
    event = copy / "events" / "smoke.yaml"
    assert load_config(event).scenario.name == "smoke"


def test_an_event_far_from_any_config_folder(tmp_path):
    shutil.copy(EVENTS / "smoke.yaml", tmp_path / "alone.yaml")
    with pytest.raises(ValueError, match="no config folder"):
        load_config(tmp_path / "alone.yaml")

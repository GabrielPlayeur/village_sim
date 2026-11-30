"""Clock, graph and action validation."""

import pytest
from pydantic import ValidationError

from village.config import check_config
from village.models.activity import Activity
from village.models.content import SimSettings
from village.models.llm_io import Action
from village.world.actions import check, execute, legal_actions
from village.world.clock import Clock


def test_clock_maps_ticks_to_periods():
    clock = Clock(24)
    assert [clock.time_of_day(t) for t in (0, 6, 12, 18, 24)] == [
        "morning",
        "afternoon",
        "evening",
        "night",
        "morning",
    ]
    assert clock.day(23) == 1 and clock.day(24) == 2
    assert clock.starts_night(18) and not clock.starts_night(19)
    assert clock.next_dawn(20) == 24


def test_ticks_per_day_must_split_in_four():
    with pytest.raises(ValidationError):
        SimSettings(ticks_per_day=10)


def test_next_step_follows_shortest_path(sim):
    assert sim.graph.next_step("inn", "inn") is None
    assert sim.graph.next_step("inn", "square") == "square"
    assert sim.graph.next_step("inn", "guard_post") == "square"


def test_unknown_ids_in_config_are_rejected(config):
    config.characters[0].home = "castle"
    with pytest.raises(ValueError, match="castle"):
        check_config(config)


@pytest.mark.parametrize(
    "action, reason",
    [
        (Action(type="continue"), "nothing_to_continue"),
        (Action(type="go_to", location="square"), None),
        (Action(type="go_to"), "missing_location"),
        (Action(type="go_to", location="forge"), "not_adjacent"),
        (Action(type="go_to", location="inn"), "not_adjacent"),
        (Action(type="go_to", location="moon"), "not_adjacent"),
        (Action(type="talk_to", target="tom"), None),
        (Action(type="talk_to"), "missing_target"),
        (Action(type="talk_to", target="mara"), "target_is_self"),
        (Action(type="talk_to", target="nobody"), "unknown_target"),
        (Action(type="talk_to", target="greta"), "target_not_here"),
        (Action(type="work", duration=3), None),
        (Action(type="work"), "missing_duration"),
        (Action(type="work", duration=9), "bad_duration"),
        (Action(type="rest", duration=1), None),
        (Action(type="rest"), "missing_duration"),
        (Action(type="rest", duration=0), "bad_duration"),
        (Action(type="give_item", item="ale_cask", target="tom"), None),
        (Action(type="give_item", target="tom"), "missing_item"),
        (Action(type="give_item", item="silver_ring", target="tom"), "item_not_owned"),
        (Action(type="give_item", item="ale_cask", target="greta"), "target_not_here"),
    ],
)
def test_action_validation(sim, action, reason):
    sim.state.npcs["tom"].location = "inn"
    assert check(sim.state, sim.graph, sim.state.npcs["mara"], action) == reason


def test_work_needs_the_workplace(sim):
    mara = sim.state.npcs["mara"]
    mara.location = "square"
    action = Action(type="work", duration=2)
    assert check(sim.state, sim.graph, mara, action) == "not_at_workplace"


def test_continue_is_legal_only_with_a_running_activity(sim):
    mara = sim.state.npcs["mara"]
    mara.activity = Activity(type="work", location="inn", start_tick=0, duration=4)
    assert check(sim.state, sim.graph, mara, Action(type="continue")) is None


def test_every_listed_legal_action_passes_validation(sim):
    sim.state.npcs["tom"].location = "inn"
    mara = sim.state.npcs["mara"]
    for action in legal_actions(sim.state, sim.graph, mara):
        if action.type in ("work", "rest"):
            action.duration = 2
        assert check(sim.state, sim.graph, mara, action) is None


def test_give_item_moves_the_item(sim):
    sim.state.npcs["tom"].location = "inn"
    mara = sim.state.npcs["mara"]
    execute(sim.state, mara, Action(type="give_item", item="ale_cask", target="tom"))
    assert mara.inventory == []
    assert "ale_cask" in sim.state.npcs["tom"].inventory

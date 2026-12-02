"""Clock, graph and action validation."""

import pytest
from conftest import run_ticks, talk, work
from pydantic import ValidationError

from village.config import check_config
from village.models.activity import Activity
from village.models.content import SimSettings
from village.models.llm_io import Action
from village.world.actions import check, legal_actions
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


def test_next_step_goes_through_the_tavern(sim):
    graph = sim.state.graph
    assert graph.next_step("tavern", "tavern") is None
    assert graph.next_step("tavern", "farm") == "farm"
    assert graph.next_step("farm", "house_1") == "tavern"


def test_the_map_is_a_star(sim):
    leaves = [loc.id for loc in sim.state.world.locations if loc.id != "tavern"]
    assert sim.state.graph.neighbors("tavern") == sorted(leaves)
    for leaf in leaves:
        assert sim.state.graph.neighbors(leaf) == ["tavern"]


def test_moving_between_two_leaves_takes_two_ticks(sim):
    sim.controller.actions["tom"] = [
        Action(type="go_to", location="tavern"),
        Action(type="go_to", location="farm"),
    ]
    run_ticks(sim, 1)
    assert sim.state.npcs["tom"].location == "tavern"
    run_ticks(sim, 1)
    assert sim.state.npcs["tom"].location == "farm"


def test_unknown_ids_in_config_are_rejected(config):
    config.world.edges.append(("tavern", "castle"))
    with pytest.raises(ValueError, match="castle"):
        check_config(config)


@pytest.mark.parametrize(
    "action, reason",
    [
        (Action(type="continue"), "nothing_to_continue"),
        (Action(type="go_to", location="farm"), None),
        (Action(type="go_to"), "missing_location"),
        (Action(type="go_to", location="tavern"), "already_here"),
        (Action(type="go_to", location="moon"), "unknown_location"),
        (Action(type="go_to", location="house_2"), None),  # two steps away
        (Action(type="go_to", location="farm", companions=["tom"]), None),
        (
            Action(type="go_to", location="farm", companions=["greta"]),
            "companion_not_here",
        ),
        (
            Action(type="go_to", location="farm", companions=["mara"]),
            "companion_is_self",
        ),
        (work(2, companions=["tom"]), None),
        (work(2, companions=["tom", "greta"]), "companion_not_here"),
        (talk("tom"), None),
        (talk("tom", topic=None), "missing_topic"),
        (talk("tom", topic="  "), "missing_topic"),
        (talk(None), "missing_target"),
        (talk("mara"), "target_is_self"),
        (talk("nobody"), "unknown_target"),
        (talk("greta"), "target_not_here"),
        (work(1), None),
        (work(8), None),
        (work(0), "bad_duration"),
        (work(9), "bad_duration"),
        (work(None), "missing_duration"),
        (work(kind=None), "missing_task_kind"),
        (work(text=None), "missing_task"),
        (work(text=" "), "missing_task"),
        (work(text="w " * 12), None),
        (work(text="w " * 13), "task_too_long"),
    ],
)
def test_action_validation(sim, action, reason):
    sim.state.npcs["tom"].location = "tavern"
    assert check(sim.state, sim.state.npcs["mara"], action) == reason


def test_tasks_can_be_done_anywhere(sim):
    for npc in sim.state.npcs.values():
        npc.location = "farm"
        for kind in ("work", "craft", "leisure", "expression", "rest"):
            assert check(sim.state, npc, work(2, kind=kind)) is None


def test_only_people_here_and_free_can_be_asked_along(sim):
    """Nobody is asked from afar, nor in the middle of a conversation."""
    tom, mara = sim.state.npcs["tom"], sim.state.npcs["mara"]
    action = Action(type="go_to", location="farm", companions=["tom"])
    tom.location = "farm"
    assert check(sim.state, mara, action) == "companion_not_here"
    tom.location = "tavern"
    assert check(sim.state, mara, action) is None
    sim.state.talking["tom"] = "greta"
    assert check(sim.state, mara, action) == "companion_busy"


def test_continue_needs_a_task_with_time_left(sim):
    mara = sim.state.npcs["mara"]
    mara.activity = Activity(type="task", location="tavern", start_tick=0, duration=4)
    assert check(sim.state, mara, Action(type="continue")) is None
    sim.tick = 4
    assert check(sim.state, mara, Action(type="continue")) == "nothing_to_continue"


def test_every_listed_legal_action_passes_validation(sim):
    sim.state.npcs["tom"].location = "tavern"
    mara = sim.state.npcs["mara"]
    actions = legal_actions(sim.state, mara)
    assert {action.type for action in actions} == {"go_to", "talk_to", "do_task"}
    for action in actions:
        if action.type == "talk_to":
            action.topic = "bread"
        if action.type == "do_task":
            action = work(2, companions=action.companions)
        if action.type == "go_to" and action.location is None:
            action.location = "farm"
        assert check(sim.state, mara, action) is None


def test_a_map_that_is_not_a_star_is_rejected(config):
    config.world.edges.append(("farm", "bakery"))
    with pytest.raises(ValueError, match="does not touch tavern"):
        check_config(config)

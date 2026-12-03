"""The schedule of an event: news that reaches everybody at a set hour."""

import pytest
from conftest import events_of, run_ticks
from pydantic import ValidationError

from village.models.content import Beat, Scenario
from village.models.records import Snapshot
from village.world.state import restored_state, situation_at


def _festival(sim, hour=7):
    sim.config.scenario.schedule = [Beat(day=1, hour=hour, news="The festival began.")]


def test_news_reaches_everybody_at_its_hour_and_stays_in_the_situation(sim):
    _festival(sim)
    run_ticks(sim, 1)  # 6 o'clock: not yet
    assert "festival" not in sim.state.situation
    run_ticks(sim, 1)
    assert "Day 1, morning: The festival began." in sim.state.situation
    assert sim.state.situation.endswith("At night everyone sleeps at home.")
    (event,) = events_of(sim, "announced")
    assert set(event.actors) == set(sim.state.npcs)
    for npc in sim.state.npcs.values():
        news = [m for m in npc.memories.entries if m.content == "The festival began."]
        assert [m.kind for m in news] == ["background"]  # does not fade
    # Something to act on now: everybody decides at that hour.
    decided = {e.actors[0] for e in events_of(sim, "action") if e.tick == 1}
    assert decided == set(sim.state.npcs)


def test_a_restored_state_knows_the_news_of_its_time(sim):
    _festival(sim)
    npcs = list(sim.state.npcs.values())
    assert "festival" not in situation_at(sim.config, npcs, 0)
    assert "festival" in situation_at(sim.config, npcs, 1)
    saved = Snapshot(tick=2, day=1, time_of_day="morning", npcs={})
    restored = restored_state(sim.config, saved)
    assert "The festival began." in restored.situation


def test_beats_happen_while_people_are_awake_and_within_the_run():
    with pytest.raises(ValidationError):
        Beat(day=1, hour=2, news="x")
    with pytest.raises(ValidationError):
        Scenario(name="x", days=2, schedule=[Beat(day=3, hour=18, news="x")])


def test_an_end_at_23_comes_before_the_night_and_its_reflection(sim):
    clock = sim.clock
    end = clock.tick_at(3, 23)
    assert not clock.is_night(end) and clock.starts_night(end + 1)

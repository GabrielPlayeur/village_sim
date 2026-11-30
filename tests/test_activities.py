"""Durative activities, triggers, races and nights."""

import pytest
from conftest import events_of, run_ticks

from village.models.llm_io import Action
from village.models.social import Opinion
from village.sim.perception import remember


def _work(duration):
    return Action(type="work", duration=duration)


def test_npc_keeps_working_without_calls_until_the_end(sim):
    sim.controller.actions["mara"] = [_work(5)]
    run_ticks(sim, 6)
    ticks = [c.clock.tick for c in sim.controller.decide_calls if c.card.id == "mara"]
    assert ticks == [0, 5]


def _greta_visits_mara(sim, affinity):
    """Greta reaches the inn at tick 0, while Mara starts a long shift."""
    sim.state.npcs["greta"].location = "square"
    sim.state.npcs["mara"].opinions["greta"] = Opinion(affinity=affinity, note="")
    sim.controller.actions["mara"] = [_work(8)]
    sim.controller.actions["greta"] = [Action(type="go_to", location="inn")]


@pytest.mark.parametrize("affinity, interrupted", [(3, True), (-3, True), (2, False)])
def test_arrival_triggers_only_when_relevant(sim, affinity, interrupted):
    _greta_visits_mara(sim, affinity)
    run_ticks(sim, 2)
    assert ("mara" in sim.controller.who_decided(1)) is interrupted


def test_arrival_trigger_is_recorded_everywhere(sim):
    _greta_visits_mara(sim, 4)
    sim.controller.actions["mara"].append(Action(type="continue"))
    run_ticks(sim, 2)
    context = next(
        c
        for c in sim.controller.decide_calls
        if c.card.id == "mara" and c.clock.tick == 1
    )
    assert [t.type for t in context.triggers] == ["arrival"]
    assert context.activity_remaining == 7
    action = next(
        e for e in events_of(sim, "action") if e.tick == 1 and e.actors[0] == "mara"
    )
    assert action.payload["triggers"][0]["type"] == "arrival"
    assert action.payload["outcome"] == "executed"
    interruption = events_of(sim, "activity_interrupted")[0]
    assert interruption.payload["continued"] is True
    assert sim.state.npcs["mara"].activity.type == "work"


def test_departures_trigger_nothing(sim):
    sim.state.npcs["greta"].location = "inn"
    sim.controller.actions["mara"] = [_work(8)]
    sim.controller.actions["greta"] = [Action(type="go_to", location="square")]
    run_ticks(sim, 2)
    assert "mara" not in sim.controller.who_decided(1)


def test_arrival_cooldown(sim):
    _greta_visits_mara(sim, 4)
    sim.controller.actions["mara"].append(Action(type="continue"))
    go = lambda place: Action(type="go_to", location=place)
    # Arrives at ticks 0, 2 and 4: seen by Mara at ticks 1, 3 and 5.
    sim.controller.actions["greta"] += [
        go("square"),
        go("inn"),
        go("square"),
        go("inn"),
    ]
    run_ticks(sim, 6)
    ticks = [c.clock.tick for c in sim.controller.decide_calls if c.card.id == "mara"]
    assert 1 in ticks and 3 not in ticks and 5 in ticks


def test_important_memory_interrupts_despite_cooldown(sim):
    sim.controller.actions["mara"] = [_work(8)]
    run_ticks(sim, 1)
    mara = sim.state.npcs["mara"]
    mara.last_arrival_trigger = 0
    remember(sim, mara, "observation", "A minor thing.", "x", importance=6)
    remember(sim, mara, "observation", "Fire!", "x", importance=7)
    run_ticks(sim, 1)
    context = sim.controller.decide_calls[-1]
    assert context.card.id == "mara"
    assert [t.detail for t in context.triggers] == ["Fire!"]


def test_illegal_action_becomes_rest(sim):
    sim.controller.actions["mara"] = [Action(type="go_to", location="forge")]
    run_ticks(sim, 1)
    payload = next(e for e in events_of(sim, "action") if e.actors == ["mara"]).payload
    assert payload["outcome"] == "illegal"
    assert payload["reason"] == "not_adjacent"
    assert payload["executed"]["type"] == "rest"


def test_losing_a_race_is_a_conflict_and_keeps_the_activity(sim):
    """Both want the same partner; only one can have them."""
    for npc in ("mara", "tom", "greta"):
        sim.state.npcs[npc].location = "inn"
    sim.controller.actions["mara"] = [_work(8), Action(type="talk_to", target="greta")]
    run_ticks(sim, 1)
    remember(sim, sim.state.npcs["mara"], "observation", "News!", "x", importance=9)
    remember(sim, sim.state.npcs["tom"], "observation", "News!", "x", importance=9)
    sim.controller.actions["tom"] = [Action(type="talk_to", target="greta")]
    run_ticks(sim, 1)
    actions = {e.actors[0]: e.payload for e in events_of(sim, "action") if e.tick == 1}
    outcomes = sorted(actions[npc]["outcome"] for npc in ("mara", "tom"))
    assert outcomes == ["conflict", "executed"]
    loser = "mara" if actions["mara"]["outcome"] == "conflict" else "tom"
    assert actions[loser]["reason"] == "target_busy"
    assert actions[loser]["executed"]["type"] == "continue"
    assert sim.state.npcs[loser].activity.remaining(sim.tick) > 0
    memories = {m.content: m for m in sim.state.npcs[loser].memories.entries}
    memory = memories["I looked for Greta, who was busy with someone else."]
    assert memory.importance < sim.settings.interrupt_importance


def test_illegal_attempts_are_not_remembered(sim):
    """Remembering them would help weak models and blur the legality metric."""
    sim.controller.actions["mara"] = [Action(type="go_to", location="forge")]
    run_ticks(sim, 1)
    assert sim.state.npcs["mara"].memories.entries == []


def test_mutual_talk_gives_one_conversation(sim):
    sim.state.npcs["tom"].location = "inn"
    sim.controller.actions["mara"] = [Action(type="talk_to", target="tom")]
    sim.controller.actions["tom"] = [Action(type="talk_to", target="mara")]
    run_ticks(sim, 1)
    assert len(events_of(sim, "conversation_started")) == 1
    outcomes = [
        e.payload["outcome"]
        for e in events_of(sim, "action")
        if e.actors[0] in ("mara", "tom")
    ]
    assert sorted(outcomes) == ["executed", "interrupted"]


def test_night_walk_home_and_sleep_without_calls(sim):
    sim.state.npcs["mara"].location = "guard_post"  # three edges away from home
    sim.controller.actions = {}
    sim.tick = 18
    run_ticks(sim, 6)
    assert sim.controller.decide_calls == []
    assert sim.state.npcs["mara"].location == "inn"
    assert all(npc.is_asleep for npc in sim.state.npcs.values())
    run_ticks(sim, 1)
    assert len(sim.controller.who_decided(24)) == 4


def test_night_news_waits_until_dawn(sim):
    sim.tick = 18
    run_ticks(sim, 1)
    remember(sim, sim.state.npcs["mara"], "observation", "A scream!", "x", importance=9)
    run_ticks(sim, 6)
    context = next(c for c in sim.controller.decide_calls if c.card.id == "mara")
    assert context.clock.tick == 24
    assert "important_memory" in [t.type for t in context.triggers]


def test_work_stops_at_nightfall(sim):
    sim.tick = 16
    sim.controller.actions["mara"] = [_work(8)]
    run_ticks(sim, 1)
    assert sim.state.npcs["mara"].activity.end_tick == 18

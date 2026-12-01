"""Durative activities, triggers, races and nights."""

import pytest
from conftest import contents, events_of, run_ticks, say, talk, work

from village.models.llm_io import Action
from village.models.social import Opinion
from village.sim.perception import remember


def test_npc_keeps_working_without_calls_until_the_end(sim):
    sim.controller.actions["mara"] = [work(5)]
    run_ticks(sim, 6)
    ticks = [c.clock.tick for c in sim.controller.decide_calls if c.card.id == "mara"]
    assert ticks == [0, 5]


def _greta_visits_mara(sim, affinity):
    """Greta reaches the inn at tick 0, while Mara starts a long shift."""
    sim.state.npcs["greta"].location = "farm"
    sim.state.npcs["mara"].opinions["greta"] = Opinion(affinity=affinity, note="")
    sim.controller.actions["mara"] = [work(8)]
    sim.controller.actions["greta"] = [Action(type="go_to", location="tavern")]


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
    assert sim.state.npcs["mara"].activity.task == "sweeping the floor"


def test_departures_trigger_nothing(sim):
    sim.state.npcs["greta"].location = "tavern"
    sim.controller.actions["mara"] = [work(8)]
    sim.controller.actions["greta"] = [Action(type="go_to", location="farm")]
    run_ticks(sim, 2)
    assert "mara" not in sim.controller.who_decided(1)


def test_arrival_cooldown(sim):
    _greta_visits_mara(sim, 4)
    sim.controller.actions["mara"].append(Action(type="continue"))
    go = lambda place: Action(type="go_to", location=place)
    # Arrives at ticks 0, 2 and 4: seen by Mara at ticks 1, 3 and 5.
    sim.controller.actions["greta"] += [
        go("farm"),
        go("tavern"),
        go("farm"),
        go("tavern"),
    ]
    run_ticks(sim, 6)
    ticks = [c.clock.tick for c in sim.controller.decide_calls if c.card.id == "mara"]
    assert 1 in ticks and 3 not in ticks and 5 in ticks


def test_important_memory_interrupts_despite_cooldown(sim):
    sim.controller.actions["mara"] = [work(8)]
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
    sim.controller.actions["mara"] = [Action(type="go_to", location="tavern")]
    run_ticks(sim, 1)
    payload = next(e for e in events_of(sim, "action") if e.actors == ["mara"]).payload
    assert payload["outcome"] == "illegal"
    assert payload["reason"] == "not_adjacent"
    assert payload["executed"]["task"] == "resting"


def test_losing_a_race_is_a_conflict_and_keeps_the_activity(sim):
    """Both want the same partner; only one can have them."""
    for npc in ("mara", "tom", "greta"):
        sim.state.npcs[npc].location = "tavern"
    sim.controller.actions["mara"] = [work(8), talk("greta")]
    run_ticks(sim, 1)
    remember(sim, sim.state.npcs["mara"], "observation", "News!", "x", importance=9)
    remember(sim, sim.state.npcs["tom"], "observation", "News!", "x", importance=9)
    sim.controller.actions["tom"] = [talk("greta")]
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
    sim.controller.actions["mara"] = [Action(type="go_to", location="tavern")]
    run_ticks(sim, 1)
    assert sim.state.npcs["mara"].memories.entries == []


def test_mutual_talk_gives_one_conversation(sim):
    sim.state.npcs["tom"].location = "tavern"
    sim.controller.actions["mara"] = [talk("tom")]
    sim.controller.actions["tom"] = [talk("mara")]
    run_ticks(sim, 1)
    assert len(events_of(sim, "conversation_started")) == 1
    outcomes = [
        e.payload["outcome"]
        for e in events_of(sim, "action")
        if e.actors[0] in ("mara", "tom")
    ]
    assert sorted(outcomes) == ["executed", "interrupted"]


def test_night_walk_home_and_sleep_without_calls(sim):
    sim.state.npcs["mara"].location = "guard_post"
    sim.controller.actions = {}
    sim.tick = 18
    run_ticks(sim, 6)
    assert sim.controller.decide_calls == []
    assert sim.state.npcs["mara"].location == "tavern"
    assert all(npc.is_asleep for npc in sim.state.npcs.values())
    run_ticks(sim, 1)
    assert len(sim.controller.who_decided(24)) == 8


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
    sim.controller.actions["mara"] = [work(8)]
    run_ticks(sim, 1)
    assert sim.state.npcs["mara"].activity.end_tick == 18


def test_task_events_record_text_kind_place_and_time(sim):
    sim.controller.actions["mara"] = [work(3, kind="craft", text="mending a chair")]
    run_ticks(sim, 1)
    event = next(e for e in events_of(sim, "activity_started") if e.actors == ["mara"])
    assert event.payload["time_of_day"] == "morning"
    activity = event.payload["activity"]
    assert (activity["task"], activity["task_kind"]) == ("mending a chair", "craft")
    assert (activity["location"], activity["duration"]) == ("tavern", 3)


def test_people_present_notice_a_task_and_the_actor_remembers_its_end(sim):
    sim.state.npcs["tom"].location = "tavern"
    sim.controller.actions["mara"] = [work(3)]
    run_ticks(sim, 1)
    place = "the Copper Kettle tavern"
    seen = f"Mara is sweeping the floor at {place}."
    assert seen in contents(sim.state.npcs["tom"])
    assert seen not in contents(sim.state.npcs["greta"])
    assert contents(sim.state.npcs["mara"]) == [f"Tom is dozing at {place}."]
    run_ticks(sim, 3)
    assert "I finished sweeping the floor." in contents(sim.state.npcs["mara"])


def test_latecomers_notice_a_running_task(sim):
    sim.controller.actions["mara"] = [work(6)]
    sim.controller.actions["tom"] = [work(1), Action(type="go_to", location="tavern")]
    run_ticks(sim, 1)
    assert not any("Mara" in text for text in contents(sim.state.npcs["tom"]))
    run_ticks(sim, 1)
    assert "Mara is sweeping the floor at the Copper Kettle tavern." in contents(
        sim.state.npcs["tom"]
    )


def test_latecomers_do_not_notice_a_finished_task(sim):
    sim.controller.actions["mara"] = [work(1, text="singing")]
    sim.controller.actions["tom"] = [work(1), Action(type="go_to", location="tavern")]
    run_ticks(sim, 2)
    assert not any("singing" in text for text in contents(sim.state.npcs["tom"]))


def test_tasks_do_not_change_relationships(sim):
    sim.state.npcs["tom"].location = "tavern"
    before = {n.id: dict(n.opinions) for n in sim.state.npcs.values()}
    run_ticks(sim, 10)
    assert {n.id: n.opinions for n in sim.state.npcs.values()} == before


def test_an_abandoned_task_is_logged_and_remembered(sim):
    sim.controller.actions["mara"] = [work(6), Action(type="go_to", location="farm")]
    run_ticks(sim, 2)
    remember(sim, sim.state.npcs["mara"], "observation", "Fire!", "x", importance=9)
    run_ticks(sim, 1)
    (event,) = events_of(sim, "activity_interrupted")
    assert event.payload["remaining"] == 4
    assert event.payload["continued"] is False
    assert "I left sweeping the floor unfinished." in contents(sim.state.npcs["mara"])
    assert "I finished sweeping the floor." not in contents(sim.state.npcs["mara"])


def test_an_imposed_rest_is_seen_and_remembered_by_nobody(sim):
    sim.state.npcs["tom"].location = "tavern"
    sim.controller.actions["tom"] = [work(1, text="humming")]
    sim.controller.actions["mara"] = [work(99)]
    run_ticks(sim, 2)
    everything = contents(sim.state.npcs["tom"]) + contents(sim.state.npcs["mara"])
    assert not any("resting" in text for text in everything)
    started = [e for e in events_of(sim, "activity_started") if e.actors == ["mara"]]
    assert started[0].payload["activity"]["duration"] == 1


def test_an_invalid_output_is_a_fallback_and_not_a_choice(sim):
    sim.controller.valid = False
    run_ticks(sim, 1)
    actions = events_of(sim, "action")
    assert {a.payload["outcome"] for a in actions} == {"fallback"}
    assert not any(contents(npc) for npc in sim.state.npcs.values())


def test_the_target_of_a_talk_keeps_its_task(sim):
    sim.state.npcs["tom"].location = "tavern"
    sim.controller.actions["tom"] = [work(6)]
    sim.controller.actions["mara"] = [work(1), talk("tom")]
    sim.controller.lines = [say("Hello.", end=True)]
    run_ticks(sim, 2)
    assert sim.state.npcs["tom"].activity.remaining(sim.tick) == 4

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


def _two_want_greta(sim, second_choice):
    """Mara and Tom, both free, both want Greta at tick 0; the loser then chooses
    `second_choice`."""
    for npc in ("mara", "tom", "greta"):
        sim.state.npcs[npc].location = "tavern"
    sim.controller.actions["mara"] = [talk("greta"), second_choice]
    sim.controller.actions["tom"] = [talk("greta"), second_choice]
    sim.controller.actions["greta"] = [work(8, text="milking the cow")]
    run_ticks(sim, 1)
    actions = [e.payload for e in events_of(sim, "action") if e.tick == 0]
    first = {a["call_id"]: a for a in actions}
    loser = next(
        e.actors[0]
        for e in events_of(sim, "action")
        if e.payload["outcome"] == "conflict"
    )
    winner = "tom" if loser == "mara" else "mara"
    return loser, winner, first


def test_a_free_npc_who_loses_a_race_chooses_again_in_the_same_tick(sim):
    loser, winner, _ = _two_want_greta(sim, work(2, text="wiping the tables"))
    assert sim.controller.who_decided(0).count(loser) == 2
    again = [c for c in sim.controller.decide_calls if c.card.id == loser][-1]
    names = {npc.id: npc.name for npc in sim.state.npcs.values()}
    assert again.triggers[-1].type == "missed"
    assert again.triggers[-1].detail == (
        f"You wanted to talk to Greta, but Greta is now talking with {names[winner]}."
    )
    seen = {person.id: person.doing for person in again.present}
    assert seen["greta"] == f"talking with {names[winner]}"
    targets = {a.target for a in again.legal_actions if a.type == "talk_to"}
    assert not targets & {"greta", winner}
    actions = [e for e in events_of(sim, "action") if e.actors[0] == loser]
    assert [a.payload["outcome"] for a in actions] == ["conflict", "executed"]
    assert actions[0].payload["executed"] is None  # stayed free, no imposed rest
    assert [a.payload["attempt"] for a in actions] == [1, 2]
    assert sim.state.npcs[loser].activity.task == "wiping the tables"


def test_a_second_chance_is_the_last_one(sim):
    """Asking for someone shown as busy is the model's fault: no third call."""
    loser, _, _ = _two_want_greta(sim, talk("greta"))
    assert sim.controller.who_decided(0).count(loser) == 2
    last = [e for e in events_of(sim, "action") if e.actors[0] == loser][-1]
    assert (last.payload["outcome"], last.payload["reason"]) == (
        "illegal",
        "target_busy",
    )


def test_a_second_decide_call_has_its_own_id(sim):
    """Resuming a run finds each answer by its call id: two calls, two ids."""
    import asyncio

    from village.agents.contexts import decide_context
    from village.agents.controller import LLMController
    from village.models.activity import Trigger

    class Caller:
        async def call(self, requests):
            self.ids = [request.call_id for request in requests]
            raise RuntimeError("enough")

    caller = Caller()
    controller = LLMController(caller, sim.settings, 0)
    free = [Trigger(type="activity_ended", detail="You are free now.")]
    context = decide_context(sim.state, sim.settings, sim.state.npcs["mara"], free)
    for attempt, expected in ((1, "decide-0-mara"), (2, "decide-0-mara-2")):
        with pytest.raises(RuntimeError):
            asyncio.run(controller.decide([context], attempt))
        assert caller.ids == [expected]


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


def _mara_works_then_talks(sim, lines=()):
    """Mara starts 4h of work at tick 0; at tick 1 something makes her talk to Tom."""
    from village.models.activity import Trigger

    sim.state.npcs["tom"].location = "tavern"
    sim.controller.actions["mara"] = [work(4, text="polishing the mugs"), talk("tom")]
    sim.controller.actions["tom"] = [work(8, kind="craft", text="mending a coat")]
    sim.controller.lines = list(lines) or [say("Hello.", end=True)]
    run_ticks(sim, 1)
    sim.state.npcs["mara"].pending_triggers.append(
        Trigger(type="important_memory", detail="Something to tell Tom.")
    )
    run_ticks(sim, 1)


def test_a_conversation_pauses_the_task_and_work_resumes_after(sim):
    _mara_works_then_talks(sim)
    mara = sim.state.npcs["mara"]
    assert mara.activity.type == "talk_to" and mara.paused.task == "polishing the mugs"
    run_ticks(sim, 1)  # tick 2: the talk is over, the task goes on
    assert mara.activity.type == "task" and mara.activity.task == "polishing the mugs"
    # 4h, minus 1 of work and 1 of talk, resumed at tick 2
    assert (mara.activity.start_tick, mara.activity.duration) == (2, 2)
    assert "mara" not in sim.controller.who_decided(2)
    assert not any("unfinished" in text for text in contents(mara))
    run_ticks(sim, 2)
    assert "I finished polishing the mugs." in contents(mara)


def test_leaving_a_task_still_abandons_it(sim):
    sim.controller.actions["mara"] = [work(4, text="polishing the mugs")]
    run_ticks(sim, 1)
    from village.models.activity import Trigger

    sim.state.npcs["mara"].pending_triggers.append(
        Trigger(type="important_memory", detail="x")
    )
    sim.controller.actions["mara"] = [Action(type="go_to", location="farm")]
    run_ticks(sim, 1)
    mara = sim.state.npcs["mara"]
    assert mara.paused is None
    assert "I left polishing the mugs unfinished." in contents(mara)


def test_a_paused_task_does_not_survive_the_night(sim):
    _mara_works_then_talks(sim)
    sim.state.npcs["mara"].paused = sim.state.npcs["mara"].paused.model_copy(
        update={"duration": 40}
    )
    sim.tick = 18
    run_ticks(sim, 1)
    assert sim.state.npcs["mara"].paused is None


def test_the_day_so_far_counts_conversations_and_hours(sim):
    _mara_works_then_talks(sim)
    run_ticks(sim, 1)
    today = sim.state.npcs["mara"].today
    assert len(today.talks) == 1 and today.hours == {"work": 2}
    assert (today.talks[0].with_name, today.talks[0].hour) == ("Tom", 7)
    tom = sim.state.npcs["tom"]
    assert tom.today.talks[0].with_name == "Mara" and tom.today.hours["craft"] == 3
    sim.tick = 24
    run_ticks(sim, 1)
    assert sim.state.npcs["mara"].today.talks == []


def test_the_decide_prompt_shows_the_hour_the_day_and_what_people_do(sim):
    from village.agents.contexts import decide_context
    from village.agents.prompts import render

    _mara_works_then_talks(sim)
    run_ticks(sim, 1)
    context = decide_context(sim.state, sim.settings, sim.state.npcs["mara"], [])
    for style in ("full", "short"):
        user = render("decide", context, style)[1].content
        assert "It is day 1, 9:00 (morning)." in user  # tick 3
        assert (
            "Your day so far: 2h of work. You talked with Tom (the weather at 7:00)."
            in user
        )
        assert (
            "Tom (tom), villager: affinity +2. Good customer. Now: mending a coat."
            in user
        )

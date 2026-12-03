"""Walking anywhere, step by step, and going somewhere together."""

from conftest import events_of, run_ticks, say, talk, work

from village.models.llm_io import Action
from village.world.actions import check, legal_actions


def go(place, *companions):
    return Action(type="go_to", location=place, companions=list(companions))


def test_a_walk_takes_one_tick_whatever_the_distance(sim):
    sim.state.npcs["tom"].location = "house_1"
    sim.state.npcs["greta"].location = "tavern"
    sim.controller.actions["tom"] = [go("farm")]
    run_ticks(sim, 1)
    tom = sim.state.npcs["tom"]
    assert tom.location == "farm"
    assert tom.activity.label == "just arrived from Tom's house"
    walked = [m.content for m in tom.memories.entries if m.kind == "own_action"]
    assert walked[0] == (
        "I went from Tom's house to the farm, by the Copper Kettle tavern."
    )
    greta = [m.content for m in sim.state.npcs["greta"].memories.entries]
    assert "Tom passed by on the way to the farm." in greta
    run_ticks(sim, 1)
    assert "tom" in sim.controller.who_decided(1)


def _here(sim, *npcs):
    for npc in npcs:
        sim.state.npcs[npc].location = "tavern"


def _actions(sim, tick):
    return [e for e in events_of(sim, "action") if e.tick == tick]


def _ask(sim, answer, ask=None):
    """At tick 0, Mara asks Tom (busy mending a coat since before) to come to the farm;
    Tom answers `answer`."""
    _here(sim, "tom")
    sim.state.npcs["tom"].activity = None
    sim.controller.actions["tom"] = [work(8, text="mending a coat")]
    run_ticks(sim, 1)  # Tom starts mending; Mara idles
    sim.controller.actions["mara"] = [ask or go("farm", "tom")]
    sim.controller.actions["tom"].append(answer)
    from village.models.activity import Trigger

    sim.state.npcs["mara"].pending_triggers.append(
        Trigger(type="important_memory", detail="Joss needs us.")
    )
    sim.state.npcs["mara"].activity = None
    run_ticks(sim, 1)


def test_the_one_asked_is_asked_in_the_same_tick_with_the_reason(sim):
    _ask(sim, answer=go("farm", "mara"))
    asked = [c for c in sim.controller.decide_calls if c.card.id == "tom"][-1]
    assert asked.clock.tick == 1
    assert [t.type for t in asked.triggers] == ["invited"]
    assert asked.triggers[0].detail == (
        'Mara asks you to go to the farm together. Mara\'s reason: "test" '
        "Saying yes means leaving mending a coat (7h left). "
        'To accept, answer go_to with "mara" in companions; any other action is a no. '
        "You are free to refuse."
    )


def test_an_accepted_request_takes_both_along(sim):
    sim.state.npcs["greta"].location = "tavern"
    _ask(sim, answer=go("farm", "mara"))
    mara, tom = sim.state.npcs["mara"], sim.state.npcs["tom"]
    assert mara.location == tom.location == "farm"
    assert tom.activity.type == "go_to" and tom.activity.companions == ["mara"]
    outcomes = {e.actors[0]: e.payload for e in _actions(sim, 1)}
    assert outcomes["mara"]["outcome"] == "executed"
    assert outcomes["mara"]["executed"]["companions"] == ["tom"]
    assert (outcomes["tom"]["outcome"], outcomes["tom"]["reason"]) == (
        "interrupted",
        "taken_along",
    )
    assert "I left mending a coat unfinished." in [
        m.content for m in tom.memories.entries
    ]
    greta = [m.content for m in sim.state.npcs["greta"].memories.entries]
    assert "Mara and Tom left for the farm." in greta


def test_a_refusal_is_carried_out_and_the_one_who_asked_chooses_again(sim):
    _ask(sim, answer=Action(type="continue"))
    tom = sim.state.npcs["tom"]
    assert tom.location == "tavern" and tom.activity.task == "mending a coat"
    first = next(e.payload for e in _actions(sim, 1) if e.actors[0] == "mara")
    assert (first["outcome"], first["reason"]) == ("conflict", "companion_declined")
    again = [c for c in sim.controller.decide_calls if c.card.id == "mara"][-1]
    assert again.triggers[-1].detail == (
        "You asked Tom to go to the farm with you, but no one wanted to "
        "(Tom is mending a coat)."
    )


def test_the_request_goes_first_even_if_the_other_wanted_to_talk(sim):
    """Tom, choosing at the same tick, wanted to talk to Mara: he is asked anyway,
    and his answer replaces that choice."""

    _here(sim, "tom")
    sim.controller.actions["mara"] = [go("farm", "tom")]
    sim.controller.actions["tom"] = [talk("mara"), go("farm", "mara")]
    run_ticks(sim, 1)
    tom_calls = [c for c in sim.controller.decide_calls if c.card.id == "tom"]
    assert [t.type for t in tom_calls[-1].triggers] == ["invited"]
    first = next(e.payload for e in _actions(sim, 0) if e.actors[0] == "tom")
    assert (first["outcome"], first["reason"]) == ("interrupted", "invited")
    assert not events_of(sim, "conversation_started")
    assert sim.state.npcs["tom"].location == "farm"


def test_two_who_ask_each_other_the_same_go_without_being_asked(sim):
    _here(sim, "tom")
    sim.controller.actions["mara"] = [go("farm", "tom")]
    sim.controller.actions["tom"] = [go("farm", "mara")]
    run_ticks(sim, 1)
    assert sim.state.npcs["mara"].location == sim.state.npcs["tom"].location == "farm"
    assert sorted(c.card.id for c in sim.controller.decide_calls) == sorted(
        sim.controller.who_decided(0)
    )  # no invitation call
    reasons = sorted(
        str(e.payload["reason"])
        for e in _actions(sim, 0)
        if e.actors[0] in ("mara", "tom")
    )
    assert reasons == ["None", "taken_along"]


def test_a_group_is_asked_one_by_one_and_whoever_accepts_comes(sim):
    _here(sim, "tom", "greta", "finn")
    sim.controller.actions["mara"] = [go("farm", "tom", "greta", "finn")]
    sim.controller.actions["tom"] = [work(2), go("farm", "mara")]
    sim.controller.actions["greta"] = [work(2), Action(type="continue")]
    sim.controller.actions["finn"] = [work(2), go("farm", "mara")]
    run_ticks(sim, 1)
    places = {
        npc: sim.state.npcs[npc].location for npc in ("mara", "tom", "greta", "finn")
    }
    assert places == {"mara": "farm", "tom": "farm", "greta": "tavern", "finn": "farm"}
    invited = [
        c
        for c in sim.controller.decide_calls
        if c.triggers and c.triggers[0].type == "invited"
    ]
    assert {c.card.id for c in invited} == {"tom", "greta", "finn"}
    assert (
        invited[0]
        .triggers[0]
        .detail.startswith(
            "Mara asks Tom, Greta and Finn (you among them) to go to the farm together."
        )
    )


def test_people_present_see_a_walk_and_who_walks_together(sim):
    from village.agents.contexts import decide_context

    sim.state.npcs["edda"].location = "farm"
    _ask(sim, answer=go("farm", "mara"))
    context = decide_context(sim.state, sim.settings, sim.state.npcs["edda"], [])
    seen = {person.id: person.doing for person in context.present}
    assert seen["mara"] == "just arrived from the Copper Kettle tavern with Tom"


def test_a_task_can_be_done_with_someone_who_agrees(sim):
    sim.state.npcs["greta"].location = "tavern"
    together = work(3, kind="craft", text="fixing the cart", companions=["tom"])
    _ask(sim, answer=work(2, text="helping", companions=["mara"]), ask=together)
    mara, tom = sim.state.npcs["mara"], sim.state.npcs["tom"]
    assert mara.activity.task == tom.activity.task == "fixing the cart"
    assert (mara.activity.companions, tom.activity.companions) == (["tom"], ["mara"])
    assert tom.activity.remaining(sim.tick) == mara.activity.remaining(sim.tick)
    greta = [m.content for m in sim.state.npcs["greta"].memories.entries]
    assert "Mara is fixing the cart with Tom at the Copper Kettle tavern." in greta


def _agree_in_talk(sim, answer_accepts=True):
    """Mara talks to Tom and proposes to go to the farm; Tom answers."""
    from village.models.llm_io import Proposal

    _here(sim, "tom")
    sim.controller.actions["tom"] = [work(8, text="mending a coat")]
    sim.controller.actions["mara"] = [talk("tom")]
    sim.controller.lines = [
        say(
            "Come to the farm with me.", propose=Proposal(type="go_to", location="farm")
        ),
        say("Yes, let's go." if answer_accepts else "No.", come_along=answer_accepts),
        say("Pity.", end=True),
    ]
    run_ticks(sim, 1)


def test_an_agreement_in_a_talk_ends_it_and_locks_the_next_tick(sim):
    _agree_in_talk(sim)
    ended = events_of(sim, "conversation_ended")[0].payload
    assert (ended["why"], ended["turns"]) == ("agreed", 2)
    calls = len(sim.controller.decide_calls)
    run_ticks(sim, 1)
    assert not {"mara", "tom"} & set(sim.controller.who_decided(1))
    assert len(sim.controller.decide_calls) - calls == len(
        sim.controller.who_decided(1)
    )
    mara, tom = sim.state.npcs["mara"], sim.state.npcs["tom"]
    assert mara.location == tom.location == "farm"
    agreed = next(e.payload for e in _actions(sim, 1) if e.actors[0] == "mara")
    assert (agreed["outcome"], agreed["reason"]) == ("executed", "agreed")
    assert agreed["thought"] == "Come to the farm with me."
    assert mara.agreement is None and tom.agreement is None


def test_a_refused_proposal_lets_the_talk_go_on(sim):
    _agree_in_talk(sim, answer_accepts=False)
    assert len(events_of(sim, "utterance")) == 3
    run_ticks(sim, 1)
    assert sim.state.npcs["mara"].location == "tavern"
    assert "mara" in sim.controller.who_decided(1)


def test_the_one_who_proposes_is_shown_to_the_other(sim):
    from village.agents.prompts import render

    _agree_in_talk(sim)
    answer = sim.controller.speak_calls[1]
    assert answer.proposal == (
        "Mara proposes that you go to the farm together, right after this."
    )
    assert answer.proposal in render("speak", answer, "full")[1].content


def test_nobody_can_be_asked_from_afar(sim):
    from village.world.actions import check

    action = work(2, text="fixing the cart", companions=["greta"])
    assert check(sim.state, sim.state.npcs["mara"], action) == "companion_not_here"


def test_letting_the_other_go_alone_is_not_coming_along(sim):
    _agree_in_talk(sim, answer_accepts=False)
    assert sim.state.npcs["tom"].agreement is None


def test_go_to_a_person_walks_to_where_they_are_now(sim):
    sim.state.npcs["tom"].location = "farm"
    mara = sim.state.npcs["mara"]
    to_tom = Action(type="go_to", target="tom")
    assert to_tom in legal_actions(sim.state, mara)
    sim.controller.actions["mara"] = [to_tom]
    run_ticks(sim, 1)
    assert mara.location == "farm"
    (walk,) = [e for e in events_of(sim, "action") if e.actors[0] == "mara"]
    assert walk.payload["executed"]["location"] == "farm"


def test_go_to_a_person_checks_the_person(sim):
    mara = sim.state.npcs["mara"]
    tom = sim.state.npcs["tom"]
    tom.location = mara.location
    assert check(sim.state, mara, Action(type="go_to", target="tom")) == "already_here"
    assert check(sim.state, mara, Action(type="go_to", target="king")) == (
        "unknown_target"
    )
    assert check(sim.state, mara, Action(type="go_to", target="mara")) == (
        "target_is_self"
    )


def test_accepting_with_the_asker_as_target_goes_to_the_place(sim):
    """Tom answered Bram's invitation with target "bram": that means "with Bram"."""
    _ask(
        sim,
        answer=Action(
            type="go_to", target="mara", location="farm", companions=["mara"]
        ),
    )
    mara, tom = sim.state.npcs["mara"], sim.state.npcs["tom"]
    assert mara.location == tom.location == "farm"
    outcomes = {e.actors[0]: e.payload for e in _actions(sim, 1)}
    assert outcomes["tom"]["reason"] == "taken_along"


def test_walking_to_someone_already_here_gets_a_second_try(sim):
    """Tom wrote go_to target "mara" to get her alone: told she is here, he talks."""
    mara, tom = sim.state.npcs["mara"], sim.state.npcs["tom"]
    tom.location = mara.location
    sim.controller.actions["tom"] = [
        Action(type="go_to", target="mara"),
        Action(type="talk_to", target="mara", topic="the wool"),
    ]
    run_ticks(sim, 1)
    first, second = [
        e.payload for e in events_of(sim, "action") if e.actors[0] == "tom"
    ]
    assert (first["outcome"], first["reason"], first["executed"]) == (
        "illegal",
        "already_here",
        None,
    )
    assert second["outcome"] == "executed" and second["attempt"] == 2
    retry = sim.controller.decide_calls[-1]
    assert "Mara is here: talk_to Mara" in retry.triggers[-1].detail

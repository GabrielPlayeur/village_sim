"""Nightly reflection, plans, and what they change during the next day."""

import pytest
from conftest import events_of, run_ticks, work

from village.agents.contexts import decide_context
from village.agents.prompts import render
from village.llm.parsing import parse_output
from village.models.llm_io import (
    IntentionUpdate,
    OpinionUpdate,
    PlanItem,
    ReflectOutput,
)
from village.models.social import Intention, PlanSlot
from village.recording.summary import invalid_references
from village.sim.perception import remember
from village.sim.triggers import is_relevant_arrival

NIGHT = 18


def _reflect(opinions=(), intentions=(), plan=()):
    return ReflectOutput(
        opinions=list(opinions), intentions=list(intentions), plan=list(plan)
    )


def _slot(period="morning", location="tavern", **fields):
    return PlanItem(time_of_day=period, location=location, activity="chat", **fields)


def _intend(text="Help Tom", continues=None, because=()):
    return IntentionUpdate(
        text=text, continues=continues, because_memory_ids=list(because)
    )


def _night(sim, output, npc="mara"):
    """Run the first tick of the night with a scripted reflection."""
    sim.controller.reflections = {npc: output}
    sim.tick = NIGHT
    run_ticks(sim, 1)
    return sim.state.npcs[npc]


def _dropped(sim):
    event = next(e for e in events_of(sim, "reflect") if e.actors == ["mara"])
    return event.payload["dropped"]


def test_one_reflection_per_npc_per_day(sim):
    run_ticks(sim, 48)
    calls = [(c.card.id, c.clock.day) for c in sim.controller.reflect_calls]
    assert len(calls) == len(set(calls)) == 16
    assert {c.clock.tick for c in sim.controller.reflect_calls} == {18, 42}


def test_opinions_are_updated_and_clamped(sim):
    output = _reflect(
        opinions=[
            OpinionUpdate(npc="tom", note="A thief.", affinity=-9),
            OpinionUpdate(npc="mara", note="Me.", affinity=5),
            OpinionUpdate(npc="king", note="?", affinity=1),
        ]
    )
    mara = _night(sim, output)
    assert mara.opinions["tom"].affinity == -5
    assert mara.opinions["tom"].note == "A thief."
    assert _dropped(sim) == {
        "affinity_clamped": 1,
        "opinion_unknown_npc": 2,
        "too_few_plan_slots": 1,
    }


def test_intentions_keep_their_provenance(sim):
    memory = remember(sim, sim.state.npcs["mara"], "observation", "Tom fell.", "x")
    mara = _night(sim, _reflect(intentions=[_intend(because=[memory.id, "m99"])]))
    (intention,) = mara.active_intentions
    assert intention.id == "int_mara_1_1"
    assert intention.because_memory_ids == [memory.id]
    assert _dropped(sim)["unknown_memory"] == 1


def test_continued_intentions_keep_their_id_and_others_stop(sim):
    mara = _night(sim, _reflect(intentions=[_intend("A"), _intend("B")]))
    sim.controller.reflections = {
        "mara": _reflect(
            intentions=[
                _intend("A again", continues="int_mara_1_1"),
                _intend("C", continues="int_mara_9_9"),
            ]
        )
    }
    sim.tick = NIGHT + 24
    run_ticks(sim, 1)
    texts = {i.id: (i.text, i.active) for i in mara.intentions}
    assert texts == {
        "int_mara_1_1": ("A again", True),
        "int_mara_1_2": ("B", False),
        "int_mara_2_1": ("C", True),
    }
    last = events_of(sim, "reflect")[-8:]
    dropped = next(e.payload["dropped"] for e in last if e.actors == ["mara"])
    assert dropped["unknown_continued_intention"] == 1


def test_array_limits_are_enforced_in_code(sim):
    output = _reflect(
        intentions=[_intend(str(n)) for n in range(5)], plan=[_slot()] * 7
    )
    mara = _night(sim, output)
    assert len(mara.active_intentions) == 3
    assert len(mara.plan) == 5
    assert _dropped(sim)["too_many_intentions"] == 2
    assert _dropped(sim)["too_many_plan_slots"] == 2


def test_plan_references_are_resolved_or_dropped(sim):
    output = _reflect(
        intentions=[_intend()],
        plan=[
            _slot("morning", intention_id="new_1", with_npc="tom"),
            _slot("afternoon", intention_id="new_3", with_npc="king"),
            _slot("evening", location="moon"),
        ],
    )
    mara = _night(sim, output)
    assert [(s.intention_id, s.with_npc) for s in mara.plan] == [
        ("int_mara_1_1", "tom"),
        (None, None),
    ]
    assert _dropped(sim) == {
        "plan_unknown_intention": 1,
        "plan_unknown_npc": 1,
        "plan_unknown_location": 1,
    }


def test_slots_of_one_period_share_it(sim):
    mara = _night(sim, _reflect(plan=[_slot(), _slot("evening"), _slot()]))
    spans = [(s.start_tick, s.end_tick) for s in mara.plan]
    assert spans == [(24, 27), (27, 30), (36, 42)]


def test_a_failed_reflection_keeps_opinions_and_intentions(sim):
    mara = sim.state.npcs["mara"]
    mara.intentions = [Intention(id="int_mara_0_1", npc="mara", text="X", day=0)]
    remember(sim, mara, "observation", "Something.", "x")
    before = dict(mara.opinions)
    sim.controller.reflections_valid = False
    _night(sim, _reflect(intentions=[_intend()], plan=[_slot()]))
    assert mara.opinions == before
    assert [i.text for i in mara.active_intentions] == ["X"]
    assert mara.plan == []
    assert mara.last_reflection == -1


def test_only_new_memories_are_reflected_upon(sim):
    mara = sim.state.npcs["mara"]
    remember(sim, mara, "observation", "Day one.", "x")
    _night(sim, _reflect())
    remember(sim, mara, "observation", "Late at night.", "x")
    sim.tick = NIGHT + 24
    run_ticks(sim, 1)
    contexts = [c for c in sim.controller.reflect_calls if c.card.id == "mara"]
    assert [m.content for m in contexts[0].memories] == ["Day one."]
    assert [m.content for m in contexts[1].memories] == ["Late at night."]


def test_memory_limit_keeps_the_important_ones(sim):
    sim.settings.reflect_memory_limit = 2
    mara = sim.state.npcs["mara"]
    for content, importance in (("big", 6), ("small", 1), ("medium", 4)):
        remember(sim, mara, "observation", content, "x", importance)
    _night(sim, _reflect())
    context = next(c for c in sim.controller.reflect_calls if c.card.id == "mara")
    assert [m.content for m in context.memories] == ["big", "medium"]


def test_plan_slot_triggers_a_decision(sim):
    mara = sim.state.npcs["mara"]
    mara.plan = [
        PlanSlot(
            day=1,
            start_tick=3,
            end_tick=6,
            time_of_day="morning",
            location="house_2",
            activity="visit Greta",
        )
    ]
    sim.controller.actions["mara"] = [work(8)]
    run_ticks(sim, 4)
    context = sim.controller.decide_calls[-1]
    assert (context.card.id, context.clock.tick) == ("mara", 3)
    assert [t.type for t in context.triggers] == ["plan_slot"]


def test_arrival_is_relevant_through_intentions_and_plan(sim):
    aldric = sim.state.npcs["aldric"]  # affinity +1 towards mara
    assert not is_relevant_arrival(sim, aldric, "mara")
    intention = Intention(id="i", npc="aldric", text="Watch Mara closely", day=1)
    aldric.intentions = [intention]
    assert is_relevant_arrival(sim, aldric, "mara")
    intention.text = "Rest tomorrow"
    assert not is_relevant_arrival(sim, aldric, "tom")
    intention.active = False
    aldric.plan = [
        PlanSlot(
            day=1,
            start_tick=0,
            end_tick=6,
            time_of_day="morning",
            location="tavern",
            activity="drink",
            with_npc="tom",
        )
    ]
    assert is_relevant_arrival(sim, aldric, "tom")


def test_unknown_intention_is_dropped_but_the_action_stands(sim):
    sim.controller.actions["mara"] = [work(2, intention_id="int_mara_7_7")]
    run_ticks(sim, 1)
    action = next(e for e in events_of(sim, "action") if e.actors == ["mara"])
    assert action.payload["outcome"] == "executed"
    assert action.payload["intention_id"] is None
    counts = invalid_references(sim.events.events)
    assert counts["decide"] == {"unknown_intention": 1}


def test_known_intention_follows_the_activity(sim):
    mara = sim.state.npcs["mara"]
    mara.intentions = [Intention(id="int_mara_0_1", npc="mara", text="X", day=0)]
    sim.controller.actions["mara"] = [work(2, intention_id="int_mara_0_1")]
    run_ticks(sim, 1)
    assert mara.activity.intention_id == "int_mara_0_1"


def test_opinions_and_intentions_reach_the_prompts(sim):
    mara = _night(
        sim,
        _reflect(
            opinions=[OpinionUpdate(npc="tom", note="A dear fellow.", affinity=5)],
            intentions=[_intend("Throw a feast")],
        ),
    )
    sim.state.npcs["tom"].location = mara.location
    context = decide_context(sim.state, sim.settings, mara, [])
    for style in ("full", "short"):
        text = render("decide", context, style)[1].content
        assert "affinity +5. A dear fellow." in text
        assert "(int_mara_1_1) Throw a feast" in text


@pytest.mark.parametrize("key", ["with", "with_npc"])
def test_reflect_parsing_uses_the_with_key(key):
    raw = (
        '{"opinions": [], "intentions": [], "plan": [{"time_of_day": "evening", '
        f'"location": "tavern", "activity": "drink", "{key}": "tom"}}]}}'
    )
    output, error = parse_output("reflect", raw)
    assert error is None
    assert output.plan[0].with_npc == "tom"


def test_display_names_are_taken_for_ids(sim):
    """Models often write the name shown in the prompt instead of the id."""
    output = _reflect(
        opinions=[
            OpinionUpdate(npc="Tom", note="A thief.", affinity=-2),
            OpinionUpdate(npc="Greta (greta)", note="Kind.", affinity=1),
        ],
        plan=[
            _slot("morning", location="the Copper Kettle tavern", with_npc="Tom (tom)"),
            _slot("afternoon", location="Copper_Kettle_tavern"),
            _slot("evening", location="Guard post"),
        ],
    )
    mara = _night(sim, output)
    assert mara.opinions["tom"].note == "A thief."
    assert mara.opinions["greta"].note == "Kind."
    assert [(s.location, s.with_npc) for s in mara.plan] == [
        ("tavern", "tom"),
        ("tavern", None),
        ("guard_post", None),
    ]
    assert _dropped(sim) == {}

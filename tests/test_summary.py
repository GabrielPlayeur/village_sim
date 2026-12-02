"""The metrics of a run."""

import asyncio
import json

from conftest import TEST_EVENT, mock_options

from village.config import load_config
from village.llm.mock import MockLLM
from village.models.records import Event
from village.recording.metrics import (
    affinity_metrics,
    fact_metrics,
    intention_metrics,
    plan_metrics,
)
from village.recording.report import format_summary
from village.recording.run_dir import create_run_dir
from village.run import TASKS
from village.sim.engine import run_simulation


def _events(*specs):
    return [
        Event(seq=n, tick=tick, type=type, actors=actors, payload=payload)
        for n, (tick, type, actors, payload) in enumerate(specs)
    ]


def _intention(id, seeds=(), exposed=(), text="x"):
    return {
        "id": id,
        "text": text,
        "seed_ids": list(seeds),
        "exposed_seed_ids": list(exposed),
    }


def _reflect(tick, npc="a", intentions=(), plan=(), opinions=()):
    payload = {
        "intentions": list(intentions),
        "plan": list(plan),
        "opinion_changes": list(opinions),
    }
    return (tick, "reflect", [npc], payload)


def _tick(tick, period="morning", **positions):
    return (
        tick,
        "tick_started",
        list(positions),
        {"time_of_day": period, "positions": positions},
    )


def _action(tick, intention_id, type="do_task", outcome="executed"):
    payload = {
        "outcome": outcome,
        "executed": {"type": type},
        "intention_id": intention_id,
    }
    return (tick, "action", ["a"], payload)


def test_intention_metrics():
    events = _events(
        _reflect(
            18,
            intentions=[
                _intention("i1", seeds=["s"], text="same"),
                _intention("i2", exposed=["s"], text="same"),
                _intention("i3", text="other"),
                _intention("i4", text="more"),
            ],
        ),
        _tick(24, a="tavern"),
        _action(24, "i1"),
        _action(24, "i2", type="continue"),
        _action(24, "i3", outcome="conflict"),
        _reflect(42, intentions=[_intention("i5")]),  # last night: no chance to act
    )
    metrics = intention_metrics(events)
    assert metrics["formed"] == 5
    assert metrics["by_origin"] == {"seeded": 1, "exposed": 1, "emergent": 3}
    assert metrics["seeded_share"] == 0.2
    assert metrics["acted_on_share"] == 0.25
    assert metrics["exact_duplicates"] == 1


def test_plan_metrics_need_half_of_the_slot():
    def slot(start, end, place):
        return {"start_tick": start, "end_tick": end, "location": place}

    plan = [slot(24, 28, "tavern"), slot(28, 32, "tavern"), slot(48, 52, "tavern")]
    places = {25: "tavern", 26: "tavern", 29: "tavern"}
    events = _events(
        _reflect(18, plan=plan),
        *[_tick(t, a=places.get(t, "well")) for t in range(24, 33)],
    )
    # 2 of 4 ticks, then 1 of 4; the third slot lies beyond the run.
    assert plan_metrics(events) == {"slots": 2, "followed": 1, "adherence": 0.5}


def test_affinity_metrics():
    def change(npc, old, new):
        return {"npc": npc, "old": old, "new": new}

    events = _events(
        (0, "run_started", ["a", "b"], {}),
        _reflect(18, "a", opinions=[change("b", 0, 3)]),
        _reflect(18, "b"),
        _reflect(42, "a", opinions=[change("b", 3, 1)]),
        _reflect(42, "b", opinions=[change("a", 2, 2)]),
    )
    metrics = affinity_metrics(events)
    assert (
        metrics["mean_absolute_change_per_day"] == 1.25
    )  # (3 + 2) / (2 pairs, 2 days)
    assert metrics["most_changed_pairs"] == [
        {"from": "a", "to": "b", "start": 0, "end": 1}
    ]


def test_fact_metrics():
    def memory(npc, kind, source, tick, seeds=("s",)):
        entry = {
            "kind": kind,
            "source": source,
            "content": "t",
            "seed_ids": list(seeds),
        }
        return (tick, "memory_added", [npc], {"memory": entry})

    events = _events(
        (2, "fact_given", ["a"], {"seed_id": "s", "text": "t"}),
        memory("a", "background", "background", 2),
        memory("b", "heard", "a", 5),
        memory("b", "overheard", "c", 6),  # b knew it already
        memory("c", "observation", "a", 7),  # seeing is not being told
        memory("d", "heard", "a", 8, seeds=()),  # words without the fact
    )
    fact = fact_metrics(events)["s"]
    assert fact["reached"] == 2
    assert fact["by_via"] == {"start": 1, "told": 1, "whispered": 0, "overheard": 0}
    assert [(s["npc"], s["from"], s["via"]) for s in fact["spread"]] == [
        ("a", "background", "start"),
        ("b", "a", "told"),
    ]


def test_summary_contains_every_metric(tmp_path):
    config = load_config(TEST_EVENT)
    run_dir = create_run_dir(tmp_path, config, mock_options())
    clients = dict.fromkeys(TASKS, MockLLM())
    asyncio.run(run_simulation(config, clients, run_dir))
    summary = json.loads((run_dir / "summary.json").read_text())
    assert set(summary["llm_calls"]) == {"decide", "speak", "reflect", "summarize"}
    assert {"by_trigger", "if_every_tick", "continue_share"} <= set(
        summary["decide_calls"]
    )
    assert {"formed", "seeded_share", "acted_on_share"} <= set(summary["intentions"])
    assert summary["plans"]["adherence"] is not None
    assert set(summary["npcs"]) == set(summary["tasks"]["per_npc"])
    assert summary["npcs"]["mara"]["traits"] == ["gossipy", "curious", "kind"]
    assert summary["tasks"]["kind_entropy"] > 0
    assert summary["whispers"]["count"] > 0
    assert {"count", "by_origin", "co_presence_episodes", "details"} <= set(
        summary["gatherings"]
    )
    for fact in summary["facts"].values():
        assert sum(fact["by_via"].values()) == fact["reached"]
    # The mock passes memories on: at least one fact goes beyond who knew it.
    assert max(fact["reached"] for fact in summary["facts"].values()) > 1
    assert summary["affinity"]["mean_absolute_change_per_day"] > 0
    assert set(summary["invalid_outputs"]) == {
        "decide",
        "speak",
        "reflect",
        "summarize",
    }
    assert set(summary["token_usage"]) == {"decide", "speak", "reflect", "summarize"}
    assert "seed_1: reached" in format_summary(summary)


def test_no_fact_means_no_seeded_or_exposed_outcome(tmp_path):
    """Ground truth for the three buckets: without facts, everything is emergent."""
    config = load_config(TEST_EVENT)
    config.scenario.facts = []
    run_dir = create_run_dir(tmp_path, config, mock_options())
    clients = dict.fromkeys(TASKS, MockLLM())
    summary = asyncio.run(run_simulation(config, clients, run_dir))
    origins = summary["intentions"]["by_origin"]
    assert origins["seeded"] == origins["exposed"] == 0
    assert origins["emergent"] > 0
    origins = summary["gatherings"]["by_origin"]
    assert origins["seeded"] == origins["exposed"] == 0


def test_actions_agreed_in_a_talk_are_not_decide_calls_whatever_their_outcome():
    """They have no trigger: an agreement that turned out impossible must not count
    as a decide call either."""
    from village.recording.summary import decide_metrics

    def action(outcome, reason, triggers, agreed_in=None):
        return {
            "triggers": triggers,
            "requested": {"type": "go_to"},
            "was_interrupted": False,
            "outcome": outcome,
            "reason": reason,
            "agreed_in": agreed_in,
        }

    free = [
        {"type": "activity_ended", "detail": "free", "npc": None, "memory_id": None}
    ]
    events = _events(
        (0, "action", ["a"], action("executed", None, free)),
        (1, "action", ["b"], action("executed", "agreed", [], "speak-0-b-2")),
        (2, "action", ["c"], action("illegal", "already_here", [], "speak-1-c-2")),
    )
    metrics = decide_metrics(events)
    assert metrics["total"] == 1 and metrics["by_trigger"] == {"activity_ended": 1}

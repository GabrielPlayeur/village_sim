"""Whole runs with the mock backend."""

import asyncio
import json

import pytest
from conftest import TEST_EVENT, mock_options

from village.agents.prompts import render
from village.config import load_config
from village.llm.mock import MockLLM
from village.models.contexts import CONTEXT_MODELS
from village.models.records import CallRecord, Event
from village.recording.run_dir import create_run_dir
from village.run import TASKS, main
from village.sim.engine import run_simulation


def _run(root, seed=1, style="full"):
    config = load_config(TEST_EVENT)
    config.scenario.seed = seed
    config.scenario.settings.prompt_style = style
    run_dir = create_run_dir(root, config, mock_options())
    mock = MockLLM()
    asyncio.run(run_simulation(config, dict.fromkeys(TASKS, mock), run_dir))
    return run_dir


def test_same_seed_gives_identical_events(tmp_path):
    first, second = _run(tmp_path), _run(tmp_path)
    assert (first / "events.jsonl").read_bytes() == (
        second / "events.jsonl"
    ).read_bytes()


def test_other_seed_gives_other_events(tmp_path):
    first, second = _run(tmp_path, seed=1), _run(tmp_path, seed=2)
    assert (first / "events.jsonl").read_bytes() != (
        second / "events.jsonl"
    ).read_bytes()


@pytest.mark.parametrize("style", ["full", "short"])
def test_logged_calls_rerender_exactly(tmp_path, style):
    run_dir = _run(tmp_path, style=style)
    lines = (run_dir / "calls.jsonl").read_text().splitlines()
    tasks = set()
    for line in lines:
        record = CallRecord.model_validate_json(line)
        context = CONTEXT_MODELS[record.task].model_validate(record.context)
        assert render(record.task, context, record.prompt_style) == record.messages
        tasks.add(record.task)
        spoken = record.parsed_output.get("whisper")
        assert record.whisper == spoken
        assert (spoken is not None) == (record.task == "speak")
    assert tasks == {"decide", "speak", "reflect", "summarize"}


def test_mock_outputs_are_always_legal(tmp_path):
    summary = json.loads((_run(tmp_path) / "summary.json").read_text())
    assert summary["illegal_actions"] == {}
    assert summary["invalid_outputs"]["decide"]["fallbacks"] == 0
    assert summary["ticks_run"] == 48


def test_no_decision_or_conversation_at_night(tmp_path):
    events = [
        Event.model_validate_json(x) for x in (_run(tmp_path) / "events.jsonl").open()
    ]
    night = {
        e.tick
        for e in events
        if e.type == "tick_started" and e.payload["time_of_day"] == "night"
    }
    assert len(night) == 12
    assert not [
        e for e in events if e.tick in night and e.type in ("action", "utterance")
    ]


def test_affinity_snapshots_every_night(tmp_path):
    snapshots = _run(tmp_path) / "snapshots"
    days = [json.loads(p.read_text()) for p in sorted(snapshots.glob("affinity_*"))]
    assert [day["day"] for day in days] == [0, 1, 2]
    assert days[0]["affinity"]["greta"]["tom"] == -4
    assert days[0]["affinity"] != days[2]["affinity"]


def test_event_call_ids_match_the_call_log(tmp_path):
    run_dir = _run(tmp_path)
    calls = {
        CallRecord.model_validate_json(x).call_id
        for x in (run_dir / "calls.jsonl").open()
    }
    events = [Event.model_validate_json(x) for x in (run_dir / "events.jsonl").open()]
    used = [
        e.payload["call_id"]
        for e in events
        if e.type in ("action", "utterance", "reflect") and e.payload["call_id"]
    ] + [
        e.payload["summary_call_id"]
        for e in events
        if e.type == "conversation_ended" and e.payload["summary_call_id"]
    ]
    assert len(used) == len(set(used)) and set(used) == calls


def test_command_line(tmp_path, capsys):
    main(
        [
            "--event",
            str(TEST_EVENT),
            "--days",
            "1",
            "--seed",
            "3",
            "--runs-dir",
            str(tmp_path),
        ]
    )
    assert "Ticks run:       24" in capsys.readouterr().out
    run_dir = next(tmp_path.iterdir())
    names = {path.name for path in run_dir.iterdir()}
    assert names == {
        "config.json",
        "run.json",
        "events.jsonl",
        "calls.jsonl",
        "summary.json",
        "snapshots",
    }

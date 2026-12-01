"""Budgets, crashes and resuming."""

import asyncio
import contextlib
import json
import os
import signal
import subprocess
import sys
import time

import pytest
from conftest import CONFIG, SMOKE, TEST_VILLAGE, mock_options
from pydantic import ValidationError

from village.config import load_config
from village.errors import BackendDown, BudgetReached, ReplayMismatch
from village.llm.budget import Budget
from village.llm.client import LLMResponse
from village.llm.mock import MockLLM
from village.models.options import BudgetLimits
from village.models.records import CallRecord
from village.recording.resume import KnownLogs, recover_logs
from village.recording.run_dir import create_run_dir, load_run_dir
from village.run import TASKS, main
from village.sim.engine import run_simulation


class Flaky(MockLLM):
    """The mock, until something happens at a given call."""

    def __init__(self, fail_at=None, failure=None):
        self.calls = 0
        self.asked = []
        self.fail_at = fail_at
        self.failure = failure

    async def complete(self, requests):
        responses = []
        for request in requests:
            self.calls += 1
            if self.fail_at is not None and self.calls >= self.fail_at:
                if isinstance(self.failure, Exception):
                    raise self.failure
                responses.append(self.failure)
                continue
            self.asked.append(request.call_id)
            responses += await super().complete([request])
        return responses


def _run(run_dir, client, known=None, budget=None):
    config, _ = load_run_dir(run_dir)
    clients = dict.fromkeys(TASKS, client)
    return asyncio.run(run_simulation(config, clients, run_dir, budget, known))


@pytest.fixture
def new_dir(tmp_path):
    def create():
        config = load_config(SMOKE, TEST_VILLAGE)
        return create_run_dir(tmp_path, config, mock_options())

    return create


@pytest.fixture
def complete(new_dir):
    """A run that nothing interrupted."""
    run_dir = new_dir()
    _run(run_dir, MockLLM())
    return run_dir


def _events(run_dir):
    return (run_dir / "events.jsonl").read_text()


def _calls(run_dir):
    lines = (run_dir / "calls.jsonl").read_text().splitlines()
    return [CallRecord.model_validate_json(line) for line in lines]


def _assert_same(run_dir, complete):
    assert _events(run_dir) == _events(complete)
    ids = [call.call_id for call in _calls(run_dir)]
    assert len(ids) == len(set(ids))
    assert sorted(ids) == sorted(call.call_id for call in _calls(complete))
    for name in ("summary.json", "snapshots/tick_00047.json"):
        found, expected = (
            json.loads((d / name).read_text()) for d in (run_dir, complete)
        )
        assert found == expected


CRASH = RuntimeError("power cut")
DOWN = LLMResponse(error="no network", must_stop=True)
REFUSED = LLMResponse(error="bad request")


@pytest.mark.parametrize("fail_at", [1, 30, 250])
@pytest.mark.parametrize("failure", [CRASH, DOWN, REFUSED])
def test_a_resumed_run_is_the_same_as_an_uninterrupted_one(
    new_dir, complete, fail_at, failure
):
    run_dir = new_dir()
    first = Flaky(fail_at, failure)
    # A few refused calls at the very end are fallbacks, which do not stop the run.
    with contextlib.suppress(RuntimeError):
        _run(run_dir, first)
    logged = {call.call_id for call in _calls(run_dir) if call.valid}
    second = Flaky()
    summary = _run(run_dir, second, recover_logs(run_dir))
    assert summary["status"] == "finished"
    assert not logged & set(second.asked)  # no call is paid twice
    _assert_same(run_dir, complete)


def test_answers_of_a_broken_batch_are_kept(new_dir):
    """The first decisions are one batch of 8: the last one fails."""
    run_dir = new_dir()
    with pytest.raises(BackendDown):
        _run(run_dir, Flaky(8, DOWN))
    assert len(_calls(run_dir)) == 7


def test_several_interruptions_in_a_row(new_dir, complete):
    run_dir = new_dir()
    known = None
    for _ in range(3):
        with pytest.raises(BackendDown):
            _run(run_dir, Flaky(60, DOWN), known)
        known = recover_logs(run_dir)
    _run(run_dir, MockLLM(), known)
    _assert_same(run_dir, complete)


def test_lines_cut_by_a_crash_are_repaired(new_dir, complete):
    run_dir = new_dir()
    with pytest.raises(RuntimeError):
        _run(run_dir, Flaky(100, CRASH))
    for name in ("events.jsonl", "calls.jsonl"):
        path = run_dir / name
        path.write_text(path.read_text()[:-20])
    _run(run_dir, MockLLM(), recover_logs(run_dir))
    _assert_same(run_dir, complete)


def test_events_are_rebuilt_from_the_calls(complete, new_dir):
    before = _events(complete)
    (complete / "events.jsonl").unlink()
    client = Flaky()
    _run(complete, client, recover_logs(complete))
    assert client.calls == 0
    assert _events(complete) == before


def test_resuming_a_finished_run_changes_nothing(complete):
    before = _events(complete), (complete / "calls.jsonl").read_text()
    client = Flaky()
    _run(complete, client, recover_logs(complete))
    assert client.calls == 0
    assert (_events(complete), (complete / "calls.jsonl").read_text()) == before


def test_a_changed_prompt_is_a_mismatch_and_loses_nothing(complete):
    before = _events(complete), (complete / "calls.jsonl").read_text()
    known = recover_logs(complete)
    known.calls[50].messages[0].content += "changed"
    with pytest.raises(ReplayMismatch, match=known.calls[50].call_id):
        _run(complete, MockLLM(), known)
    assert (_events(complete), (complete / "calls.jsonl").read_text()) == before


def test_a_changed_event_is_a_mismatch(complete):
    known = recover_logs(complete)
    known.events[100] = known.events[100].replace("tick", "tock")
    with pytest.raises(ReplayMismatch, match="event 100"):
        _run(complete, MockLLM(), known)


def test_calls_that_are_not_made_again_are_a_mismatch(new_dir):
    run_dir = new_dir()
    with pytest.raises(BackendDown):
        _run(run_dir, Flaky(60, DOWN))
    known = recover_logs(run_dir)
    ghost = known.calls[0].model_copy(update={"call_id": "ghost"})
    with pytest.raises(ReplayMismatch, match="ghost"):
        _run(run_dir, MockLLM(), KnownLogs([], [*known.calls, ghost]))


def test_status_and_stop_event(new_dir):
    run_dir = new_dir()
    with pytest.raises(BackendDown):
        _run(run_dir, Flaky(60, DOWN))
    assert json.loads((run_dir / "summary.json").read_text())["status"] == "stopped"
    last = json.loads(_events(run_dir).splitlines()[-1])
    assert last["type"] == "run_stopped"
    assert last["payload"] == {"why": "BackendDown", "detail": "no network"}
    run_dir = new_dir()
    with pytest.raises(RuntimeError):
        _run(run_dir, Flaky(60, CRASH))
    assert json.loads((run_dir / "summary.json").read_text())["status"] == "crashed"


def _record(prompt=None, completion=None):
    return CallRecord(
        call_id="c",
        task="decide",
        npc="a",
        tick=0,
        prompt_style="full",
        context={},
        messages=[{"role": "user", "content": "x" * 400}],
        raw_output="y" * 40,
        parsed_output={},
        whisper=None,
        valid=True,
        errors=[],
        retry_count=0,
        failed_outputs=[],
        latency_s=0,
        prompt_tokens=prompt,
        completion_tokens=completion,
        model="m",
        served_model=None,
        temperature=0,
    )


def test_budget_counts_cost():
    limits = BudgetLimits(price_in=1, price_out=10, max_cost_usd=0.003)
    budget = Budget(limits)
    budget.add(_record(1000, 100))
    assert budget.cost_usd == pytest.approx(0.002)
    budget.check()
    budget.add(_record(0, 100))
    with pytest.raises(BudgetReached, match="0.0030"):
        budget.check()


def test_budget_estimates_missing_usage():
    budget = Budget()
    budget.add(_record())
    assert (budget.prompt_tokens, budget.completion_tokens) == (100, 10)
    assert budget.report()["calls_with_estimated_tokens"] == 1
    assert budget.report()["cost_usd"] is None
    budget.check()  # no limit


def test_a_cost_limit_needs_prices():
    with pytest.raises(ValidationError, match="--price-in"):
        BudgetLimits(max_cost_usd=1, price_in=1)


def test_the_budget_stops_the_run_and_survives_resuming(new_dir, complete):
    run_dir = new_dir()
    with pytest.raises(BudgetReached):
        _run(run_dir, MockLLM(), budget=Budget(BudgetLimits(max_tokens=50_000)))
    spent = json.loads((run_dir / "summary.json").read_text())["usage"]
    total = spent["prompt_tokens"] + spent["completion_tokens"]
    assert 50_000 <= total < 60_000  # at most one batch too many
    calls = len(_calls(run_dir))
    # Same limit: what was spent before still counts, so nothing new is called.
    client = Flaky()
    with pytest.raises(BudgetReached):
        budget = Budget(BudgetLimits(max_tokens=50_000))
        _run(run_dir, client, recover_logs(run_dir), budget)
    assert client.calls == 0 and len(_calls(run_dir)) == calls
    _run(run_dir, MockLLM(), recover_logs(run_dir), Budget())
    _assert_same(run_dir, complete)


def test_command_line_budget_and_resume(tmp_path, capsys):
    command = ["--scenario", str(SMOKE), "--village", str(TEST_VILLAGE)]
    command += ["--runs-dir", str(tmp_path)]
    with pytest.raises(SystemExit, match="--resume"):
        main([*command, "--max-tokens-total", "50000"])
    (run_dir,) = tmp_path.iterdir()
    options = json.loads((run_dir / "run.json").read_text())
    assert options["limits"]["max_tokens"] == 50_000
    assert options["tasks"]["decide"]["model"] == "mock"
    with pytest.raises(SystemExit, match="BudgetReached"):
        main(["--resume", str(run_dir)])  # the saved limit still holds
    main(["--resume", str(run_dir), "--max-tokens-total", "99999999"])
    assert "Ticks run:       48" in capsys.readouterr().out


@pytest.mark.parametrize(
    "arguments", [[], ["--resume", "x", "--scenario", "y"], ["--resume", "nowhere"]]
)
def test_command_line_mistakes(arguments):
    with pytest.raises(SystemExit):
        main(arguments)


def test_keys_are_never_saved(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLAGE_API_KEY", "sk-secret")
    command = ["--scenario", str(SMOKE), "--days", "1", "--runs-dir", str(tmp_path)]
    main(command)
    (run_dir,) = tmp_path.iterdir()
    for path in run_dir.rglob("*"):
        assert path.is_dir() or "sk-secret" not in path.read_text()


def test_a_killed_process_can_be_resumed(tmp_path):
    """The real thing: SIGKILL, then another process with another hash seed."""
    scenario = CONFIG / "scenarios" / "rumor.yaml"

    def start(root, *arguments, hash_seed):
        return subprocess.Popen(
            [sys.executable, "-m", "village.run", *arguments],
            env=os.environ | {"PYTHONHASHSEED": str(hash_seed)},
            stdout=subprocess.DEVNULL,
            cwd=root,
        )

    arguments = ["--scenario", str(scenario), "--runs-dir", "runs"]
    whole, killed = tmp_path / "whole", tmp_path / "killed"
    whole.mkdir(), killed.mkdir()
    assert start(whole, *arguments, hash_seed=1).wait() == 0
    process = start(killed, *arguments, hash_seed=2)
    deadline = time.time() + 30
    while time.time() < deadline:
        logs = list(killed.glob("runs/*/calls.jsonl"))
        if logs and logs[0].stat().st_size > 500_000:
            break
        time.sleep(0.005)
    process.send_signal(signal.SIGKILL)
    assert process.wait() == -signal.SIGKILL
    (run_dir,) = killed.glob("runs/*")
    assert start(killed, "--resume", str(run_dir), hash_seed=3).wait() == 0
    _assert_same_logs(run_dir, next(whole.glob("runs/*")))


def _assert_same_logs(run_dir, complete):
    assert _events(run_dir) == _events(complete)
    ids = [call.call_id for call in _calls(run_dir)]
    assert len(ids) == len(set(ids)) == len(_calls(complete))

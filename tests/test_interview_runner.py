"""No network. Exercise preflight, restart protection and strict replay."""

import http.client
import json
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest

from village.evaluation import judge_runner as runner
from village.evaluation.ratings import read_ratings


def fixture():
    view = {
        "messages": [{"role": "user", "content": "I saw bread."}],
        "response": {
            "answer": "Fresh bread.",
            "emotion": "calm",
            "because_memory_ids": ["hidden_example_m123"],
        },
    }
    fields = dict(
        model="Qwen3.5-4B-v1",
        event="one",
        seed=1,
        npc="ida",
        question_id="story",
        retry_free=True,
    )
    return [(fields, dict(start=view, end=view))]


def reply(task, quote="Fresh"):
    obj = dict(review_flag=False, review_reason=None)
    if task == "single":
        for axis in runner.TASK_AXES[task]:
            obj[axis] = dict(score=4, quote=quote, reason="Direct.")
    else:
        obj["temporal_coherence"] = dict(
            score=5, start_quote=quote, end_quote=quote, reason="Stable."
        )
    return dict(raw=json.dumps(obj), finish_reason="stop", model=runner.MODEL)


def test_limit_and_resume_without_repeating_or_leaking(tmp_path):
    jobs = runner.plan(fixture())
    assert not list(tmp_path.iterdir())
    sent = []

    def send(body):
        assert "hidden_example_m123" not in str(body) and "Qwen" not in str(body)
        sent.append(body)
        return reply("single" if len(sent) == 1 else "pair")

    with pytest.raises(ValueError):
        runner.execute(jobs, tmp_path, "wrong", 2, send)
    with pytest.raises(ValueError):
        runner.execute(jobs, tmp_path, jobs["id"], 0, send)
    assert sent == []
    runner.execute(jobs, tmp_path, jobs["id"], 1, send)
    assert len(sent) == 1
    with pytest.raises(ValueError):
        runner.audit(jobs, tmp_path)
    runner.execute(jobs, tmp_path, jobs["id"], 2, send)
    runner.execute(jobs, tmp_path, jobs["id"], 2, send)
    assert len(sent) == 2
    runner.audit(jobs, tmp_path)
    runner.audit(jobs, tmp_path)
    (row,) = read_ratings(tmp_path / "ratings.csv")
    assert (row["plausibility"], row["temporal_coherence"]) == (4, 5)
    assert (tmp_path / "summary.json").is_file()


def test_interrupt_claims_request_and_blocks_resubmission(tmp_path):
    jobs = runner.plan(fixture())

    def interrupt(body):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        runner.execute(jobs, tmp_path, jobs["id"], 2, interrupt)
    with pytest.raises(ValueError):
        runner.execute(jobs, tmp_path, jobs["id"], 2, lambda _: pytest.fail("replayed"))


def test_transport_failure_preserves_claim_and_stops_batch(tmp_path):
    jobs = runner.plan(fixture())
    calls = []

    def fail(body):
        calls.append(1)
        raise RuntimeError("private data")

    with pytest.raises(ValueError, match="stopped"):
        runner.execute(jobs, tmp_path, jobs["id"], 2, fail)
    assert calls == [1]
    assert all("private data" not in p.read_text() for p in tmp_path.rglob("*.json"))
    runner.execute(jobs, tmp_path, jobs["id"], 2, lambda _: reply("pair"))
    runner.audit(jobs, tmp_path)
    (row,) = read_ratings(tmp_path / "ratings.csv")
    assert row["single_status"] == "error"
    assert row["faithfulness"] is None and row["temporal_coherence"] == 5


def test_changed_plan_and_corrupt_receipt_rejected(tmp_path):
    jobs = runner.plan(fixture())
    runner.execute(jobs, tmp_path, jobs["id"], 1, lambda _: reply("single"))
    changed = fixture()
    changed[0][1]["end"]["response"]["answer"] = "Something else."
    other = runner.plan(changed)
    with pytest.raises(ValueError):
        runner.execute(other, tmp_path, other["id"], 2, lambda _: pytest.fail())
    (receipt,) = (tmp_path / "receipts").glob("*.json")
    receipt.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        runner.execute(jobs, tmp_path, jobs["id"], 2, lambda _: pytest.fail())


def test_recovery_requires_complete_output_and_never_repairs_quotes():
    _, item = fixture()[0]
    wrong = reply("pair", "invented")
    assert runner.assess("pair", item, wrong) == ("invalid_quote", "", None)
    record = reply("pair")
    obj = json.loads(record["raw"])
    obj["temporal_coherence"].update(review_flag=False, review_reason=None)
    record["raw"] = json.dumps(obj)
    status, rule, value = runner.assess("pair", item, record)
    assert (status, rule) == ("invalid_format", "pair_redundant_review")
    assert value["temporal_coherence"]["score"] == 5
    record["finish_reason"] = "length"
    assert runner.assess("pair", item, record) == ("invalid_format", "", None)


def test_transport_checks_model_and_mode():
    choice = dict(finish_reason="stop", message={"content": "{}"})
    reply_obj = dict(model="wrong", choices=[choice], usage=None)
    with pytest.raises(ValueError):
        runner.unpack(reply_obj)
    reply_obj["model"] = runner.MODEL
    assert runner.unpack(reply_obj)["raw"] == "{}"
    choice["message"]["reasoning_content"] = "private"
    with pytest.raises(ValueError):
        runner.unpack(reply_obj)


def test_cli_is_offline_without_explicit_authorization(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts/judge_interviews.py"
    entry = runpy.run_path(str(path))["main"]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runner, "read_cases", lambda _: ({}, fixture()))
    monkeypatch.setattr(runner, "send_request", lambda *_: pytest.fail("network"))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    batch = runner.plan(fixture())["id"]
    entry([])
    for args in [
        ["--execute", batch],
        ["--max-calls", "1"],
        ["--execute", "wrong", "--max-calls", "1"],
        ["--execute", batch, "--max-calls", "1"],
        ["--run-name", "../other"],
    ]:
        with pytest.raises(SystemExit) as exc:
            entry(args)
        assert exc.value.code == 2
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("number", [1, 2])
def test_missing_first_or_last_receipt_never_causes_rebilling(tmp_path, number):
    jobs = runner.plan(fixture())
    runner.execute(jobs, tmp_path, jobs["id"], 2, lambda _: reply("single"))
    (tmp_path / "receipts" / f"{number:06d}.json").rename(tmp_path / "missing.json")
    with pytest.raises(ValueError):
        runner.execute(jobs, tmp_path, jobs["id"], 2, lambda _: pytest.fail("replayed"))


def test_transport_sends_only_explicit_headers_and_does_not_follow_redirects(
    monkeypatch,
):
    received = []

    class LocalStub:
        def __init__(self, host, timeout):
            assert host == "api.deepseek.com"

        def request(self, method, path, body, headers):
            assert (method, path) == ("POST", "/chat/completions")
            received.append((json.loads(body), headers))

        def getresponse(self):
            return SimpleNamespace(status=307)

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", LocalStub)
    monkeypatch.setenv("OPENAI_CUSTOM_HEADERS", "X-Other: sentinel")
    with pytest.raises(ValueError):
        runner.send_request({"model": runner.MODEL}, "example")
    assert len(received) == 1
    assert set(received[0][1]) == {"Authorization", "Content-Type"}
    assert "sentinel" not in str(received)


def test_cli_smoke_with_in_memory_provider(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts/judge_interviews.py"
    entry = runpy.run_path(str(path))["main"]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runner, "read_cases", lambda _: ({}, fixture()))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only")
    sent = []

    def fake(body, key):
        sent.append(body)
        assert body["thinking"] == {"type": "disabled"}
        assert key == "test-only"
        return reply("single" if len(sent) == 1 else "pair")

    monkeypatch.setattr(runner, "send_request", fake)
    entry([])
    assert sent == []
    args = ["--execute", runner.plan(fixture())["id"], "--max-calls", "1"]
    entry(args)
    entry(args)
    entry(args)
    entry(["--audit"])
    assert len(sent) == 2
    ratings = tmp_path / "runs/judge-v04/ratings.csv"
    assert read_ratings(ratings)[0]["temporal_coherence"] == 5
    assert all("test-only" not in p.read_text() for p in tmp_path.rglob("*.json"))

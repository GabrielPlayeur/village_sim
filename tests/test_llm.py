"""Schemas, parsing, retries, the OpenAI client and prompt rendering."""

import asyncio
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from village.agents.contexts import decide_context
from village.agents.controller import LLMController
from village.agents.prompts import render
from village.errors import BackendDown
from village.llm import openai_compat
from village.llm.caller import LLMCaller
from village.llm.client import LLMResponse
from village.llm.openai_compat import OpenAICompatClient
from village.llm.parsing import parse_output
from village.models.activity import Trigger
from village.models.llm_io import output_schema
from village.recording.call_log import CallLog

GOOD = (
    '{"reason": "ok", "action": {"type": "do_task", "task": "resting", '
    '"task_kind": "rest", "duration": 2}}'
)


class FakeClient:
    """Returns the given responses, one per call."""

    model = "fake"

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    async def complete(self, requests):
        self.requests += requests
        return [self.responses.pop(0) for _ in requests]


def _context(sim):
    triggers = [Trigger(type="activity_ended", detail="You are free now.")]
    return decide_context(sim.state, sim.settings, sim.state.npcs["mara"], triggers)


def _decide(sim, tmp_path, client, times=1):
    log = CallLog(tmp_path)
    controller = LLMController(LLMCaller({"decide": client}, log), sim.settings, seed=1)
    for _ in range(times):
        decisions = asyncio.run(controller.decide([_context(sim)]))
    log.close()
    return decisions[0], log.records[-1]


def _assert_strict(node):
    if isinstance(node, dict):
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert node["required"] == list(node["properties"])
        assert "$ref" not in node
        for child in node.values():
            _assert_strict(child)
    elif isinstance(node, list):
        for child in node:
            _assert_strict(child)


@pytest.mark.parametrize("task", ["decide", "speak", "reflect"])
def test_schemas_are_strict(task):
    _assert_strict(output_schema(task))


@pytest.mark.parametrize(
    "raw, error",
    [
        (GOOD, None),
        (f"```json\n{GOOD}\n```", None),
        (f"<think>maybe {{}}</think>{GOOD}", None),
        ("I will rest.", "invalid_json"),
        ('{"reason": "x", "action": {"type": "fly"}}', "invalid_schema"),
    ],
)
def test_parsing(raw, error):
    output, found = parse_output("decide", raw)
    assert found == error
    assert (output is None) == (error is not None)


def test_retry_then_success(sim, tmp_path):
    client = FakeClient(LLMResponse(text="oops"), LLMResponse(text=GOOD))
    decision, record = _decide(sim, tmp_path, client)
    assert decision.valid and decision.action.duration == 2
    assert record.retry_count == 1 and record.failed_outputs == ["oops"]
    assert client.requests[0].messages == client.requests[1].messages


def test_two_failures_give_a_flagged_fallback(sim, tmp_path):
    client = FakeClient(LLMResponse(text="oops"), LLMResponse(text="again"))
    decision, record = _decide(sim, tmp_path, client)
    assert decision.action.task == "resting"
    assert not record.valid and record.retry_count == 1
    assert record.errors == ["invalid_json", "invalid_json"]


def test_backend_errors_are_not_json_failures(sim, tmp_path):
    client = FakeClient(LLMResponse(error="timeout"), LLMResponse(text=GOOD))
    _, record = _decide(sim, tmp_path, client)
    assert record.valid and record.errors == ["backend_error"]


def test_dead_backend_stops_the_run(sim, tmp_path):
    client = FakeClient(*[LLMResponse(error="down")] * 6)
    with pytest.raises(BackendDown):
        _decide(sim, tmp_path, client, times=3)


ERROR = {"error": {"message": "no"}}


@contextmanager
def _server(status, body, before=(), headers=()):
    """A local API that always gives the same answer; yields its URL and the requests.

    `before` lists the statuses of the first answers, which are errors.
    """
    sent = []
    pending = list(before)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            sent.append(
                json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            )
            code = pending.pop(0) if pending else status
            reply = json.dumps(body if code == 200 else ERROR).encode()
            self.send_response(code)
            for name, value in headers:
                self.send_header(name, value)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", sent
    finally:
        server.shutdown()
        server.server_close()


COMPLETION = {
    "id": "1",
    "object": "chat.completion",
    "created": 0,
    "model": "m-2026-01-01",
    "choices": [
        {
            "index": 0,
            "finish_reason": "stop",
            "message": {"role": "assistant", "content": GOOD},
        }
    ],
    "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18},
}


@pytest.mark.parametrize(
    "mode, expected",
    [("schema", "json_schema"), ("object", "json_object"), ("none", None)],
)
def test_openai_client_request_and_reply(sim, tmp_path, mode, expected):
    with _server(200, COMPLETION) as (url, sent):
        client = OpenAICompatClient(
            "m", url, json_mode=mode, extra_body={"enable_thinking": False}
        )
        decision, record = _decide(sim, tmp_path, client)
    assert decision.valid
    assert (record.prompt_tokens, record.completion_tokens) == (11, 7)
    assert (record.model, record.served_model) == ("m", "m-2026-01-01")
    assert sent[0]["enable_thinking"] is False
    assert sent[0].get("response_format", {}).get("type") == expected


def test_openai_client_reads_cached_tokens_and_thinking(sim, tmp_path):
    """As vLLM answers with --enable-prompt-tokens-details and a reasoning parser."""
    body = json.loads(json.dumps(COMPLETION))
    body["usage"]["prompt_tokens_details"] = {"cached_tokens": 8}
    with _server(200, body) as (url, _):
        _, record = _decide(sim, tmp_path, OpenAICompatClient("m", url))
    assert (record.cached_tokens, record.thinking) == (8, False)
    body["choices"][0]["message"]["reasoning_content"] = "Let me think..."
    (tmp_path / "2").mkdir()
    with _server(200, body) as (url, _):
        _, record = _decide(sim, tmp_path / "2", OpenAICompatClient("m", url))
    assert record.thinking is True


def test_openai_client_reads_openrouter_cost_provider_and_reasoning(sim, tmp_path):
    body = json.loads(json.dumps(COMPLETION))
    body["provider"] = "DeepInfra"
    body["usage"] |= {
        "cost": 0.00007,
        "prompt_tokens_details": {"cached_tokens": 4},
        "completion_tokens_details": {"reasoning_tokens": 0},
    }
    with _server(200, body) as (url, _):
        _, record = _decide(sim, tmp_path, OpenAICompatClient("m", url))
    assert (record.provider, record.cost_usd) == ("DeepInfra", 0.00007)
    assert (record.reasoning_tokens, record.thinking) == (0, False)
    body["usage"]["completion_tokens_details"]["reasoning_tokens"] = 12
    (tmp_path / "2").mkdir()
    with _server(200, body) as (url, _):
        _, record = _decide(sim, tmp_path / "2", OpenAICompatClient("m", url))
    assert record.thinking is True and record.reasoning_tokens == 12


def test_the_budget_counts_billed_cost_first():
    from village.llm.budget import Budget
    from village.models.records import CallRecord
    from village.models.options import BudgetLimits

    def call(cost, prompt=1000, completion=100):
        return CallRecord.model_validate(
            {
                "call_id": "c",
                "task": "decide",
                "npc": "a",
                "tick": 0,
                "prompt_style": "full",
                "context": {},
                "messages": [],
                "raw_output": "",
                "parsed_output": {},
                "whisper": None,
                "valid": True,
                "errors": [],
                "retry_count": 0,
                "failed_outputs": [],
                "latency_s": 0,
                "prompt_tokens": prompt,
                "completion_tokens": completion,
                "model": "m",
                "served_model": "m",
                "temperature": 0.7,
                "cost_usd": cost,
            }
        )

    budget = Budget(BudgetLimits(max_cost_usd=0.0002, cost_reported=True))
    budget.add(call(0.0001))
    assert budget.cost_usd == pytest.approx(0.0001)
    budget.check()
    budget.add(call(0.00015))
    with pytest.raises(Exception, match="spent"):
        budget.check()
    priced = Budget(BudgetLimits(price_in=1, price_out=10))
    priced.add(call(None))  # no reported cost: priced estimate
    assert priced.cost_usd == pytest.approx(0.002)
    assert Budget().cost_usd is None


def test_openai_client_turns_failures_into_error_responses(sim, tmp_path):
    with _server(400, ERROR) as (url, sent):
        _, record = _decide(sim, tmp_path, OpenAICompatClient("m", url))
    assert not record.valid and record.errors == ["backend_error"] * 2
    assert len(sent) == 2  # no backoff: the request itself is bad


@pytest.fixture
def waits(monkeypatch):
    """Delays asked for, without waiting."""
    delays = []

    async def no_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(openai_compat.asyncio, "sleep", no_sleep)
    return delays


def test_backoff_then_success(sim, tmp_path, waits):
    with _server(200, COMPLETION, before=[429, 500, 503, 408]) as (url, sent):
        _, record = _decide(sim, tmp_path, OpenAICompatClient("m", url))
    assert record.valid and record.errors == [] and len(sent) == 5
    for delay, expected in zip(waits, (1, 2, 4, 8), strict=True):
        assert 0.75 * expected <= delay <= 1.25 * expected


def test_the_wait_is_bounded(waits, sim, tmp_path):
    with _server(200, COMPLETION, before=[429] * 10) as (url, _):
        _decide(sim, tmp_path, OpenAICompatClient("m", url, max_retries=10))
    assert max(waits) <= 75


def test_retry_after_is_honored(sim, tmp_path, waits):
    headers = [("Retry-After", "17")]
    with _server(200, COMPLETION, before=[429], headers=headers) as (url, _):
        _decide(sim, tmp_path, OpenAICompatClient("m", url))
    assert waits == [17]


def test_exhausted_retries_stop_the_run_without_a_fallback(sim, tmp_path, waits):
    with _server(503, ERROR) as (url, sent):
        with pytest.raises(BackendDown):
            _decide(sim, tmp_path, OpenAICompatClient("m", url, max_retries=3))
    assert len(sent) == 4
    assert (tmp_path / "calls.jsonl").read_text() == ""


@pytest.mark.parametrize("status", [401, 402, 403, 404])
def test_hopeless_errors_stop_at_once(sim, tmp_path, waits, status):
    with _server(status, ERROR) as (url, sent):
        with pytest.raises(BackendDown):
            _decide(sim, tmp_path, OpenAICompatClient("m", url))
    assert len(sent) == 1 and waits == []


def test_no_credit_is_not_a_rate_limit(sim, tmp_path, waits, monkeypatch):
    monkeypatch.setitem(ERROR["error"], "code", "insufficient_quota")
    with _server(429, ERROR) as (url, sent):
        with pytest.raises(BackendDown):
            _decide(sim, tmp_path, OpenAICompatClient("m", url))
    assert len(sent) == 1


def test_no_network_is_retried_then_stops(sim, tmp_path, waits):
    client = OpenAICompatClient("m", "http://127.0.0.1:9/v1", max_retries=2)
    with pytest.raises(BackendDown):
        _decide(sim, tmp_path, client)
    assert len(waits) == 2


def test_tokens_of_failed_attempts_count(sim, tmp_path):
    usage = {"prompt_tokens": 10, "completion_tokens": 5}
    client = FakeClient(
        LLMResponse(text="oops", **usage), LLMResponse(text=GOOD, **usage)
    )
    _, record = _decide(sim, tmp_path, client)
    assert (record.prompt_tokens, record.completion_tokens) == (20, 10)


def test_cached_tokens_and_thinking_are_logged(sim, tmp_path):
    first = LLMResponse(text="oops", prompt_tokens=100, cached_tokens=80, thinking=True)
    second = LLMResponse(text=GOOD, prompt_tokens=100, cached_tokens=None)
    _, record = _decide(sim, tmp_path, FakeClient(first, second))
    assert (record.prompt_tokens, record.cached_tokens) == (200, 80)
    assert record.thinking is True


def test_only_the_full_style_lists_legal_actions(sim):
    full = render("decide", _context(sim), "full")[1].content
    short = render("decide", _context(sim), "short")[1].content
    assert "- go_to, location: " in full
    assert "go_to, location" not in short
    for style in ("full", "short"):
        system = render("decide", _context(sim), style)[0].content
        assert "the farm (farm)" in system  # the map, shared by every NPC
        assert "Your workplace" in system


def test_short_style_keeps_present_people_with_opinions(sim):
    sim.state.npcs["greta"].location = "tavern"
    short = render("decide", _context(sim), "short")[1].content
    assert "Greta (greta), villager: affinity +3" in short

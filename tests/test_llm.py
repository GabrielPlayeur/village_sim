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
from village.llm.caller import BackendDown, LLMCaller
from village.llm.client import LLMResponse
from village.llm.openai_compat import OpenAICompatClient
from village.llm.parsing import parse_output
from village.models.activity import Trigger
from village.models.llm_io import output_schema
from village.recording.call_log import CallLog

GOOD = '{"reason": "ok", "action": {"type": "rest", "duration": 2}}'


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
    return decide_context(
        sim.state,
        sim.graph,
        sim.clock,
        sim.settings,
        sim.state.npcs["mara"],
        triggers,
        0,
    )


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
    assert decision.action.type == "rest"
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


@contextmanager
def _server(status, body):
    """A local API that always gives the same answer; yields its URL and the requests."""
    sent = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            sent.append(
                json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            )
            reply = json.dumps(body).encode()
            self.send_response(status)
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
    "model": "m",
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
    assert sent[0]["enable_thinking"] is False
    assert sent[0].get("response_format", {}).get("type") == expected


def test_openai_client_turns_failures_into_error_responses(sim, tmp_path):
    with _server(400, {"error": {"message": "no"}}) as (url, _):
        _, record = _decide(sim, tmp_path, OpenAICompatClient("m", url))
    assert not record.valid and record.errors == ["backend_error"] * 2


def test_only_the_full_style_lists_legal_actions(sim):
    full = render("decide", _context(sim), "full")[1].content
    short = render("decide", _context(sim), "short")[1].content
    assert "go_to(location=square)" in full
    assert "go_to(" not in short
    for text in (full, short):
        assert "the village square (square)" in text
        assert "Your workplace" in text


def test_short_style_keeps_present_people_with_opinions(sim):
    sim.state.npcs["greta"].location = "inn"
    short = render("decide", _context(sim), "short")[1].content
    assert "Greta (greta), blacksmith: affinity +3" in short

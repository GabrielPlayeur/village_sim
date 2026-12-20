"""Behaviour by model, and the GPU memory of the students."""

import json
import stat
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import behaviour_summary  # noqa: E402
import estimate_vram  # noqa: E402
import measure_vram  # noqa: E402

FAKE_SERVER = """#!{python}
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer

class Handler(BaseHTTPRequestHandler):
    def reply(self, body):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())
    def do_GET(self):
        self.reply({{}})
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.reply({{"timings": {{"prompt_n": 100, "prompt_ms": 50,
                                "predicted_n": 20, "predicted_ms": 1000}}}})
    def log_message(self, *args):
        pass

HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), Handler).serve_forever()
"""


def _run(folder, *, refused, imposed):
    """A one-day run: one villager awake for 18 hours, `imposed` of them lost."""
    folder.mkdir(parents=True)
    events = [
        {
            "type": "tick_started",
            "tick": tick,
            "actors": ["ann"],
            "payload": {"time_of_day": "morning"},
        }
        for tick in range(18)
    ]
    activity = {
        "type": "task",
        "task_kind": "rest",
        "is_chosen": False,
        "start_tick": 0,
        "duration": imposed,
    }
    events.append(
        {
            "type": "activity_started",
            "tick": 0,
            "actors": ["ann"],
            "payload": {"activity": activity},
        }
    )
    (folder / "events.jsonl").write_text("\n".join(map(json.dumps, events)))
    summary = {
        "status": "finished",
        "ticks_run": 24,
        "decide_calls": {"total": 10},
        "illegal_actions": {"unknown_target": refused},
        "plans": {"slots": 4, "followed": 2},
        "conversations": {"count": 3},
        "llm_calls": {"decide": 10, "speak": 5},
    }
    (folder / "summary.json").write_text(json.dumps(summary))
    return folder


def test_behaviour_is_pooled_by_model_and_the_teacher_has_one_name(tmp_path):
    _run(tmp_path / "S-v1" / "1_missing_coin_101_S-v1_1", refused=1, imposed=2)
    _run(tmp_path / "S-v1" / "1_missing_coin_101_S-v1_2", refused=3, imposed=7)
    _run(
        tmp_path / "edge" / "qwen3.6-35b-a3b" / "1_edge_ball_x_1", refused=0, imposed=0
    )
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "behaviour_missing_coin_101.txt").write_text("not a run")

    coin, edge = behaviour_summary.summarize(tmp_path)

    assert (coin["events"], coin["model"], coin["runs"]) == ("missing_coin", "S-v1", 2)
    assert coin["refused_share"] == 0.2
    assert coin["imposed_rest_share"] == 0.25  # 9 hours of 36
    assert coin["conversations_per_run"] == 3
    assert (edge["events"], edge["model"]) == ("edge", "Teacher")
    assert edge["imposed_rest_share"] == 0


def test_only_the_full_attention_cache_grows_with_the_context():
    four = estimate_vram.STUDENTS[2]
    growth = estimate_vram.cache_gib(four, 8192) - estimate_vram.cache_gib(four, 4096)
    assert growth == pytest.approx(0.125)  # 8 layers x 2 x 4 heads x 256 x 4096 x 2


def test_measure_replays_the_calls_and_reports_the_peak(tmp_path, monkeypatch):
    server = tmp_path / "llama-server"
    server.write_text(FAKE_SERVER.format(python=sys.executable))
    server.chmod(server.stat().st_mode | stat.S_IXUSR)
    model = tmp_path / "tiny.gguf"
    model.write_bytes(b"0" * 2**20)
    run = tmp_path / "run"
    run.mkdir()
    call = {
        "messages": [{"role": "user", "content": "hi"}],
        "completion_tokens": 5,
        "prompt_tokens": 9,
        "temperature": 0.7,
    }
    calls = [call | {"task": task} for task in measure_vram.SAMPLE for _ in range(4)]
    (run / "calls.jsonl").write_text("\n".join(map(json.dumps, calls)))
    (run / "summary.json").write_text('{"ticks_run": 48}')
    readings = iter([100, 600])  # before loading, loaded, then while answering
    monkeypatch.setattr(measure_vram, "gpu_memory", lambda: next(readings, 700))
    monkeypatch.setattr(measure_vram.time, "sleep", lambda seconds: None)
    out = tmp_path / "vram.csv"

    measure_vram.main(
        [str(model), "--server", str(server), "--run", str(run), "--out", str(out)]
        + ["--logs", str(tmp_path / "logs")]
    )

    header, row = out.read_text().splitlines()
    result = dict(zip(header.split(","), row.split(","), strict=True))
    assert result["result"] == "ok"
    assert (result["vram_loaded_mib"], result["vram_peak_mib"]) == ("500", "600")
    assert result["output_tokens_per_s"] == "20.0"

"""The analysis scripts."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from conftest import SMOKE, TEST_VILLAGE

from village.models.records import CallRecord
from village.run import main as run_main

SCRIPTS = Path(__file__).parent.parent / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses look their module up
    spec.loader.exec_module(module)
    return module


rerender = _load("rerender")
compare_runs = _load("compare_runs")


def _run(root, *options):
    before = set(root.iterdir())
    run_main(
        [
            "--scenario",
            str(SMOKE),
            "--village",
            str(TEST_VILLAGE),
            "--runs-dir",
            str(root),
            *options,
        ]
    )
    (run_dir,) = set(root.iterdir()) - before
    return run_dir


def _calls(run_dir):
    lines = (run_dir / "calls.jsonl").read_text().splitlines()
    return {r.call_id: r for r in map(CallRecord.model_validate_json, lines)}


def test_rerender_all_tasks_in_both_styles(tmp_path):
    run_dir = _run(tmp_path)
    calls = _calls(run_dir)
    for style in ("full", "short"):
        out = tmp_path / f"{style}.jsonl"
        rerender.main([str(run_dir), "--style", style, "--out", str(out)])
        examples = [json.loads(line) for line in out.read_text().splitlines()]
        assert {e["task"] for e in examples} == {"decide", "speak", "reflect"}
        assert len(examples) == len(calls)
        for example in examples:
            record = calls[example["call_id"]]
            *prompt, answer = example["messages"]
            assert json.loads(answer["content"]) == record.parsed_output
            if style == "full":
                assert prompt == [m.model_dump() for m in record.messages]
            if example["task"] == "decide":
                assert example["outcome"] in ("executed", "conflict", "interrupted")
                assert ("You can:" in prompt[1]["content"]) == (style == "full")


def test_a_full_run_rerenders_to_exactly_what_a_short_run_logs(tmp_path):
    """The context must hold everything both styles need."""
    full, short = _run(tmp_path), _run(tmp_path, "--prompt-style", "short")
    logged = _calls(short)
    examples = list(
        rerender.rerender_run(full, "short", ["decide", "speak", "reflect"])
    )
    assert len(examples) == len(logged)
    for example in examples:
        messages = [m.model_dump() for m in logged[example["call_id"]].messages]
        assert example["messages"][:-1] == messages


def test_rerender_can_select_tasks(tmp_path):
    examples = list(rerender.rerender_run(_run(tmp_path), "short", ["reflect"]))
    assert {e["task"] for e in examples} == {"reflect"}


def test_rerender_refuses_test_runs(tmp_path, capsys):
    run_dir = _run(tmp_path)
    config = json.loads((run_dir / "config.json").read_text())
    config["village"]["split"] = "test"
    (run_dir / "config.json").write_text(json.dumps(config))
    out = tmp_path / "out.jsonl"
    command = [str(run_dir), "--style", "short", "--out", str(out)]
    with pytest.raises(SystemExit):
        rerender.main(command)
    assert "test villages" in capsys.readouterr().err
    assert not out.exists()
    rerender.main([*command, "--allow-test"])
    assert out.exists()


def test_same_seed_has_no_distance(tmp_path):
    stories = [compare_runs.load_story(_run(tmp_path, "--seed", "2")) for _ in range(2)]
    distances = compare_runs.compare(stories)
    assert all(value in (0, None) for value in distances.values())


def test_other_seeds_diverge(tmp_path, capsys):
    runs = [
        str(_run(tmp_path, "--seed", str(seed), "--days", "4")) for seed in (1, 2, 3)
    ]
    out = tmp_path / "result.json"
    compare_runs.main([*runs, "--json", str(out)])
    assert "Scenario smoke, 3 runs" in capsys.readouterr().out
    result = json.loads(out.read_text())
    assert result["final_affinity"] > 0
    assert result["intentions"] > 0
    assert result["rumor_paths"] > 0


def test_set_distance():
    assert compare_runs.set_distance({1, 2}, {2, 3}) == pytest.approx(2 / 3)
    assert compare_runs.set_distance(set(), set()) is None


def test_runs_of_different_scenarios_are_refused(tmp_path):
    first = _run(tmp_path)
    second = _run(tmp_path)
    config = json.loads((second / "config.json").read_text())
    config["scenario"]["name"] = "other"
    (second / "config.json").write_text(json.dumps(config))
    with pytest.raises(SystemExit):
        compare_runs.main([str(first), str(second)])


def test_runs_of_different_villages_are_refused(tmp_path):
    first, second = _run(tmp_path), _run(tmp_path)
    config = json.loads((second / "config.json").read_text())
    config["village"]["seed"] = 99
    (second / "config.json").write_text(json.dumps(config))
    with pytest.raises(SystemExit):
        compare_runs.main([str(first), str(second)])

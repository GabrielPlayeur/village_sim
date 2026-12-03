"""The analysis scripts."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from conftest import TEST_EVENT

from village.llm.client import LLMResponse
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
analyse_run = _load("analyse_run")


def _run(root, *options):
    before = set(root.iterdir())
    run_main(
        [
            "--event",
            str(TEST_EVENT),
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
        assert {e["task"] for e in examples} == {
            "decide",
            "speak",
            "reflect",
            "summarize",
            "narrate",
        }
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
        rerender.rerender_run(
            full, "short", ["decide", "speak", "reflect", "summarize", "narrate"]
        )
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
    assert "test events" in capsys.readouterr().err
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
    assert "Event smoke, 3 runs" in capsys.readouterr().out
    result = json.loads(out.read_text())
    assert result["final_affinity"] > 0
    assert result["intentions"] > 0
    assert result["fact_paths"] > 0


def test_set_distance():
    assert compare_runs.set_distance({1, 2}, {2, 3}) == pytest.approx(2 / 3)
    assert compare_runs.set_distance(set(), set()) is None


def test_runs_of_different_events_are_refused(tmp_path):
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


def test_pilot_runs_are_kept_apart_and_never_rerendered(tmp_path, capsys):
    run_dir = _run(tmp_path, "--pilot", "--days", "1")
    assert run_dir.name == "pilot"
    (run_dir,) = run_dir.iterdir()
    assert json.loads((run_dir / "run.json").read_text())["pilot"] is True
    out = tmp_path / "out.jsonl"
    with pytest.raises(SystemExit):
        rerender.main([str(run_dir), "--style", "short", "--out", str(out)])
    assert "pilot runs are never training data" in capsys.readouterr().err
    assert not out.exists()


check_model = _load("check_model")


def test_check_model_flags_thinking_long_answers_and_missing_usage():
    assert len(check_model.requests(TEST_EVENT, npcs=2)) == 10  # 5 tasks, 2 NPCs
    assert {r.task for r in check_model.requests(TEST_EVENT)} == {
        "decide",
        "speak",
        "reflect",
        "summarize",
        "interview",
    }
    good = {
        "decide": '{"reason": "r", "action": {"type": "do_task", "task": "baking", '
        '"task_kind": "work", "duration": 2}}',
        "speak": '{"utterance": "Hi.", "emotion": "happy", "whisper": false, '
        '"because_memory_ids": [], "end_conversation": false}',
    }
    batch = [r for r in check_model.requests(TEST_EVENT) if r.task in good]

    def answer(request, **fields):
        usage = {"text": good[request.task], "prompt_tokens": 900}
        usage |= {"completion_tokens": 60, "served_model": "m"}
        return LLMResponse(**(usage | fields))

    assert check_model.problems(batch, [answer(r) for r in batch]) == []
    bad = [answer(batch[0], thinking=True, completion_tokens=900)]
    bad += [answer(batch[1], prompt_tokens=None, text="<think>hm</think>")]
    found = " ".join(check_model.problems(batch[:2], bad))
    assert "reasoning" in found and "900 output tokens" in found
    assert "no token usage" in found and "invalid_json" in found


timeline = _load("timeline")
compare_interviews = _load("compare_interviews")
event_diversity = _load("event_diversity")
backstory_prompt = _load("backstory_prompt")
CONFIG = SCRIPTS.parent / "config"


def test_timeline_tells_the_run_and_filters_it(tmp_path, capsys):
    run_dir = _run(tmp_path, "--days", "1")
    capsys.readouterr()
    timeline.main([str(run_dir)])
    story = capsys.readouterr().out
    assert story.startswith("Event smoke. Everybody knows:")
    assert "FACT known by Mara" in story and "--- day 1, morning (tick 0)" in story
    assert "thinks about the day:" in story
    timeline.main([str(run_dir), "--npc", "tom", "--talk", "--memories"])
    only_tom = capsys.readouterr().out
    talk = [line for line in only_tom.splitlines()[1:] if not line.startswith("---")]
    assert talk and all(line.startswith("  ") or "talking" in line for line in talk)


def test_interviews_of_two_runs_side_by_side(tmp_path, capsys):
    from village.interview import main as interview_main

    runs = [_run(tmp_path, "--days", "1", "--seed", str(seed)) for seed in (1, 2)]
    for run_dir in runs:
        interview_main([str(run_dir)])
    out = tmp_path / "cmp.md"
    compare_interviews.main([*map(str, runs), "--out", str(out)])
    page = out.read_text()
    assert page.startswith("# Interviews compared: smoke | smoke")
    assert "| Aldric (end) |" in page and "Mean distance between end answers:" in page
    with pytest.raises(SystemExit, match="missing"):
        compare_interviews.main([str(runs[0]), str(_run(tmp_path, "--days", "1"))])


def test_diversity_flags_alike_casts_but_not_twins(tmp_path, capsys):
    from village.building.build import build_event, twin_event
    from village.config import load_event
    from village.library import load_library

    library = load_library(CONFIG)
    a = build_event(library, 1, lore_id="festival")
    clone = build_event(library, 1, lore_id="potion")  # same people, not declared twin
    twin = twin_event(library, a, "dragon")
    lines, problems = event_diversity.report([a, clone])
    assert any("too alike" in p for p in problems)
    lines, problems = event_diversity.report([a, twin])
    assert problems == []
    rumor = load_event(CONFIG / "events" / "rumor.yaml")
    copy = rumor.model_copy(update={"id": "copy"}, deep=True)
    lines, problems = event_diversity.report([rumor, copy])
    assert any("backstory" in p for p in problems)


def test_the_backstory_prompt_lists_ideas_to_avoid(tmp_path, capsys):
    from village.config import load_event

    rumor = load_event(CONFIG / "events" / "rumor.yaml")
    ideas = backstory_prompt.used_ideas([rumor])
    assert "secret: She waters down the ale." in ideas
    assert "story: He rebuilt the bakery after a fire." in ideas
    assert "do not reuse" in backstory_prompt.prompt("id: x", ideas).lower()
    assert "Other villages" not in backstory_prompt.prompt("id: x")


def test_openrouter_preset_pins_the_provider_and_turns_reasoning_off(
    tmp_path, monkeypatch
):
    from village.run import build_options, build_parser

    args = build_parser().parse_args(
        ["--event", "x", "--backend", "openrouter", "--max-cost-usd", "1"]
    )
    options = build_options(args)
    assert options.tasks["decide"].model == "deepseek/deepseek-v4.1-flash-1017"
    assert options.extra_body["provider"] == {
        "order": ["deepinfra/fp8"],
        "allow_fallbacks": False,
        "require_parameters": True,
    }
    assert options.extra_body["reasoning"] == {"effort": "none"}
    assert options.limits.cost_reported and options.limits.max_cost_usd == 1
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="OPENROUTER_API_KEY"):
        run_main(
            [
                "--event",
                str(TEST_EVENT),
                "--backend",
                "openrouter",
                "--runs-dir",
                str(tmp_path),
            ]
        )
    assert not any(tmp_path.iterdir())  # no folder before the key is known
    args = build_parser().parse_args(
        ["--event", "x", "--backend", "openai", "--max-cost-usd", "1"]
    )
    with pytest.raises(ValueError, match="price"):
        build_options(args)


build_dataset = _load("build_dataset")


def test_the_dataset_keeps_clean_calls_and_counts_the_others(tmp_path):
    (tmp_path / "runs").mkdir()
    run_dir = _run(tmp_path / "runs")
    calls = _calls(run_dir)
    report = build_dataset.build([run_dir], tmp_path / "data", "short", 0.1, 4096)
    kept = (tmp_path / "data" / "train.jsonl").read_text().splitlines()
    assert len(kept) + sum(report["dropped"].values()) == len(calls)
    assert (tmp_path / "data" / "val.jsonl").read_text() == ""  # one event only
    assert report["events"] == {"train": ["smoke"], "val": []}
    example = json.loads(kept[0])
    assert (
        example["event"] == "smoke" and example["messages"][-1]["role"] == "assistant"
    )
    assert "narrate" in report["train"]
    without = build_dataset.build(
        [run_dir], tmp_path / "data2", "short", 0.1, 4096, ("decide", "speak")
    )
    assert set(without["train"]) == {"decide", "speak"}


def test_the_dataset_drops_illegal_actions_and_repeated_lines():
    decide = CallRecord.model_construct(task="decide", valid=True, parsed_output={})
    assert build_dataset.rejection(decide, "illegal") == "illegal"
    assert build_dataset.rejection(decide, "conflict") is None
    speak = CallRecord.model_construct(
        task="speak",
        valid=True,
        parsed_output={"utterance": "Good day."},
        context={"transcript": [{"speaker": "Tom", "text": "Good day."}]},
    )
    assert build_dataset.rejection(speak, None) == "repeated_line"
    broken = CallRecord.model_construct(task="speak", valid=False)
    assert build_dataset.rejection(broken, None) == "invalid"


def test_validation_events_are_chosen_by_name():
    events = [f"rumor_{n}" for n in range(20)]
    chosen = build_dataset.split_events(events, 0.1)
    assert len(chosen) == 2 and chosen == build_dataset.split_events(events[::-1], 0.1)
    assert build_dataset.split_events(["rumor_1"], 0.1) == set()


def test_analyse_run_reads_every_section(tmp_path, capsys):
    run_dir = _run(tmp_path)
    run = analyse_run.Run.load(run_dir)
    assert analyse_run.walks(run)["walk hours"] == sum(
        e["payload"]["activity"]["type"] == "go_to"
        for e in run.of_type("activity_started")
    )
    assert analyse_run.talks(run)["conversations"] == len(
        run.of_type("conversation_started")
    )
    analyse_run.main([str(run_dir)])
    analyse_run.main([str(run_dir), "--trace", "mara", "--days", "1"])
    printed = capsys.readouterr().out
    assert all(f"--- {name}" in printed for name in analyse_run.SECTIONS)
    assert " DECIDE " in printed


def test_memory_retention_counts_old_facts_still_shown():
    fact = {"id": "m1", "tick": 2, "content": "Hilda takes silver.", "seed_ids": ["s"]}
    chat = {"id": "m2", "tick": 30, "content": "Bread is dear.", "seed_ids": []}

    def call(tick, shown):
        return {
            "task": "decide",
            "npc": "mara",
            "tick": tick,
            "context": {"memories": shown},
            "messages": [{"content": " ".join(m["content"] for m in shown)}],
        }

    run = analyse_run.Run(
        "r",
        [],
        [call(30, [fact, chat]), call(31, [chat]), call(50, [chat])],
        {},
        {("mara", "m1"): fact, ("mara", "m2"): chat},
    )
    report = analyse_run.memory(run)
    assert report["old fact or finding still in the prompt"] == {
        2: "decide 1 (50%)",
        3: "decide 0 (0%)",
    }
    assert report["recalled from earlier days"][2] == "1 (33%), 2+ days: 0"
    finding = {
        "id": "m3",
        "tick": 1,
        "seed_ids": [],
        "content": ("Joss examined the fence: a rut heading north, fresh grease."),
    }
    retold = {
        "id": "m4",
        "tick": 40,
        "seed_ids": [],
        "content": ("Bram said the rut heading north had fresh grease on it."),
    }
    assert analyse_run._still_known(finding, call(41, [retold]), [retold])

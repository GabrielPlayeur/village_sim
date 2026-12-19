"""Offline checks for the interview evaluation export."""

import csv
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
from conftest import CONFIG

from village.evaluation.dataset import build
from village.interview import main as interview
from village.run import main as simulate

QUESTIONS = CONFIG / "interviews" / "default.yaml"


def read_lines(path: Path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def write_lines(path: Path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), "utf-8")


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    root = tmp_path_factory.mktemp("source")
    simulate(
        [
            "--event",
            str(CONFIG / "events" / "missing_coin_101.yaml"),
            "--backend",
            "mock",
            "--prompt-style",
            "short",
            "--days",
            "1",
            "--runs-dir",
            str(root),
            "--quiet",
        ]
    )
    run = next(root.iterdir())
    interview([str(run), "--questions", str(QUESTIONS)])
    return run


@pytest.fixture
def run(source, tmp_path):
    return shutil.copytree(source, tmp_path / "run")


def test_join_by_id_and_keep_only_visible_evidence(run, tmp_path):
    folder = run / "interviews/default"
    calls = read_lines(folder / "calls.jsonl")
    write_lines(folder / "calls.jsonl", reversed(calls))
    out = tmp_path / "export"
    stats = build([run], QUESTIONS, out)
    assert stats["runs"] == 1
    assert stats["total"]["answers"] == 140
    assert stats["by_phase"]["start"]["answers"] == 70
    assert stats["by_question"]["about_guard"]["answers"] == 14
    assert stats["pairs"]["start_end"]["total"] == 70
    assert json.loads((out / "stats.json").read_text()) == stats
    samples = {r["sample_id"]: r for r in read_lines(out / "samples.jsonl")}
    metadata = {r["call_id"]: r for r in read_lines(out / "metadata.jsonl")}
    assert len(samples) == len(metadata) == 140
    for call in calls:
        meta = metadata[call["call_id"]]
        assert meta["run_id"] == run.name
        assert meta["raw_output"] == call["raw_output"]
        sample = samples[meta["sample_id"]]
        assert set(sample) == {"sample_id", "messages", "response"}
        assert sample["messages"] == call["messages"]
        assert sample["response"] == call["parsed_output"]
        assert call["context"]["card"]["backstory"] not in str(sample)


@pytest.mark.parametrize(
    "problem,match",
    [
        ("duplicate", "duplicate"),
        ("orphan", "call_id"),
        ("missing_both", "coverage"),
        ("answer", "output"),
        ("prompt", "messages"),
        ("invalid_ref", "citation"),
        ("summary", "summary"),
        ("pilot", "pilot"),
        ("train", "test"),
        ("stopped", "finished"),
    ],
)
def test_reject_bad_data_without_replacing_previous_export(
    run, tmp_path, problem, match
):
    folder = run / "interviews/default"
    calls = read_lines(folder / "calls.jsonl")
    answers = read_lines(folder / "answers.jsonl")
    if problem == "duplicate":
        calls.append(calls[0])
    elif problem == "orphan":
        calls.pop()
    elif problem == "missing_both":
        calls.pop()
        answers.pop()
    elif problem == "answer":
        answers[0]["answer"] = "Not what I said."
    elif problem == "prompt":
        calls[0]["messages"][0]["content"] += " Extra information."
    elif problem == "invalid_ref":
        answers[0]["because_memory_ids"] = ["unseen"]
    elif problem == "summary":
        update(folder / "summary.json", answers=139)
    elif problem == "pilot":
        update(run / "run.json", pilot=True)
    elif problem == "train":
        config = json.loads((run / "config.json").read_text())
        update(run / "config.json", village={**config["village"], "split": "train"})
    elif problem == "stopped":
        update(run / "summary.json", status="stopped")
    write_lines(folder / "calls.jsonl", calls)
    write_lines(folder / "answers.jsonl", answers)
    out = tmp_path / "export"
    out.mkdir()
    (out / "samples.jsonl").write_text("previous\n")
    with pytest.raises(ValueError, match=match):
        build([run], QUESTIONS, out)
    assert (out / "samples.jsonl").read_text() == "previous\n"


def update(path, **changes):
    data = json.loads(path.read_text())
    path.write_text(json.dumps({**data, **changes}))


def test_invalid_citation_is_kept_for_audit(run, tmp_path):
    folder = run / "interviews/default"
    calls = read_lines(folder / "calls.jsonl")
    answers = read_lines(folder / "answers.jsonl")
    calls[0]["parsed_output"]["because_memory_ids"] = ["bogus", "bogus"]
    calls[0]["raw_output"] = json.dumps(calls[0]["parsed_output"])
    answers[0]["dropped"] = {"unknown_memory": 2}
    write_lines(folder / "calls.jsonl", calls)
    write_lines(folder / "answers.jsonl", answers)
    summary = json.loads((folder / "summary.json").read_text())
    summary["phases"]["start"]["unknown_memories"] += 2
    update(folder / "summary.json", **summary)
    out = tmp_path / "export"
    stats = build([run], QUESTIONS, out)
    assert stats["total"]["answers_with_unknown_ids"] == 1
    assert stats["total"]["unknown_ids"] == 2
    row = next(r for r in read_lines(out / "metadata.jsonl") if r["dropped"])
    assert row["because_memory_ids"] == []
    assert json.loads(row["raw_output"])["because_memory_ids"] == ["bogus", "bogus"]


def test_seed_pairs_and_reproducibility(run, tmp_path):
    other = shutil.copytree(run, tmp_path / "other")
    config = json.loads((other / "config.json").read_text())
    update(other / "config.json", scenario={**config["scenario"], "seed": 987})
    folder = other / "interviews/default"
    calls = read_lines(folder / "calls.jsonl")
    calls[0]["retry_count"] = 1
    write_lines(folder / "calls.jsonl", calls)
    out = tmp_path / "export"
    stats = build([run, other], QUESTIONS, out)
    assert stats["pairs"]["start_start"]["total"] == 70
    assert stats["pairs"]["start_start"]["retry_free_valid"] == 69
    meta = {r["sample_id"]: r for r in read_lines(out / "metadata.jsonl")}
    assert len(meta) == 280
    with (out / "pairs.csv").open(newline="") as file:
        pairs = list(csv.DictReader(file))
    assert len(pairs) == 210
    for row in pairs:
        left, right = meta[row["left_id"]], meta[row["right_id"]]
        assert left["npc"] == right["npc"]
        assert left["question_id"] == right["question_id"]
        if row["kind"] == "start_start":
            assert left["phase"] == right["phase"] == "start"
            assert left["seed"] < right["seed"]
        else:
            assert left["run_id"] == right["run_id"]
            assert (left["phase"], right["phase"]) == ("start", "end")
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    build([other, run], QUESTIONS, out)
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before


def test_duplicate_run_and_duplicate_condition_are_rejected(run, tmp_path):
    other = shutil.copytree(run, tmp_path / "other")
    for duplicate in (run, other):
        with pytest.raises(ValueError, match="duplicate"):
            build([run, duplicate], QUESTIONS, tmp_path / "bad")


def test_changed_cast_cannot_be_paired_under_the_same_event_name(run, tmp_path):
    other = shutil.copytree(run, tmp_path / "other")
    config = json.loads((other / "config.json").read_text())
    config["characters"][0]["backstory"] = "A different past."
    config["scenario"]["seed"] += 1
    update(other / "config.json", **config)
    with pytest.raises(ValueError, match="event definition"):
        build([run, other], QUESTIONS, tmp_path / "bad")


def test_base_and_v1_must_match_by_size_event_seed_and_phase(run, tmp_path):
    runs = []
    for model in ("Tiny-base", "Tiny-v1", "Bigger-base"):
        path = shutil.copytree(run, tmp_path / model)
        opts = json.loads((path / "run.json").read_text())
        opts["tasks"]["speak"]["model"] = model
        update(path / "run.json", **opts)
        folder = path / "interviews/default"
        calls = read_lines(folder / "calls.jsonl")
        for call in calls:
            call.update(model=model, served_model=model)
        write_lines(folder / "calls.jsonl", calls)
        update(folder / "summary.json", model=model)
        runs.append(path)
    out = tmp_path / "export"
    stats = build(runs, QUESTIONS, out)
    assert stats["pairs"]["base_v1"]["total"] == 140
    meta = {r["sample_id"]: r for r in read_lines(out / "metadata.jsonl")}
    with (out / "pairs.csv").open(newline="") as file:
        for row in csv.DictReader(file):
            if row["kind"] == "base_v1":
                left, right = meta[row["left_id"]], meta[row["right_id"]]
                assert (left["model"], right["model"]) == ("Tiny-base", "Tiny-v1")
                for key in ("event", "seed", "phase", "npc", "question_id"):
                    assert left[key] == right[key]


def test_cli_reads_only_archived_runs_and_reports_missing_unpack(run, tmp_path):
    script = CONFIG.parent / "scripts/prepare_evaluation.py"
    archives = tmp_path / "archives/eval"
    (archives / "mock").mkdir(parents=True)
    with tarfile.open(archives / "mock/run.tar.xz", "w:xz") as archive:
        archive.add(run, arcname="run")
    (archives / "reports.tar.xz").touch()
    command = [sys.executable, "-B", str(script)]
    failed = subprocess.run(
        command, check=False, cwd=tmp_path, capture_output=True, text=True
    )
    assert failed.returncode != 0
    assert "runs_archive.py unpack" in failed.stderr
    shutil.copytree(run, tmp_path / "runs/eval/mock/run")
    (tmp_path / "runs/eval/mock/extra").mkdir()
    subprocess.run(command, cwd=tmp_path, check=True)
    out = tmp_path / "runs/interview_export"
    stats = json.loads((out / "stats.json").read_text())
    assert stats["runs"] == 1
    for name, digest in stats["sha256"].items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    update(tmp_path / "runs/eval/mock/run/run.json", max_retries=15)
    stale = subprocess.run(
        command, check=False, cwd=tmp_path, capture_output=True, text=True
    )
    assert stale.returncode != 0
    assert "archive" in stale.stderr and "run.json" in stale.stderr


def test_judge_input_uses_only_response_fields(run, tmp_path):
    folder = run / "interviews/default"
    calls = read_lines(folder / "calls.jsonl")
    calls[0]["parsed_output"]["model"] = "hidden-model"
    write_lines(folder / "calls.jsonl", calls)
    out = tmp_path / "export"
    build([run], QUESTIONS, out)
    assert "hidden-model" not in (out / "samples.jsonl").read_text()

"""Questioning the NPCs of a finished run."""

import json
import shutil

import pytest
import yaml
from conftest import CONFIG, SMOKE, TEST_VILLAGE

from village.interview import main
from village.interviews.questions import load_questions, load_states
from village.interviews.report import format_report, interview_metrics
from village.llm.client import LLMResponse
from village.llm.mock import MockLLM
from village.models.interview import Answer
from village.models.records import CallRecord
from village.recording.run_dir import load_run_dir
from village.run import main as run_main

QUESTIONS = CONFIG / "interviews" / "default.yaml"
PEOPLE, COUNT = 8, 9  # questions; two of them skip the person they are about


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    """One finished run, shared by the tests of this file."""
    root = tmp_path_factory.mktemp("runs")
    command = ["--scenario", str(SMOKE), "--village", str(TEST_VILLAGE)]
    run_main([*command, "--days", "1", "--runs-dir", str(root)])
    return next(root.iterdir())


@pytest.fixture
def run_dir(played, tmp_path):
    return shutil.copytree(played, tmp_path / "run")


def _interview(run_dir, *options):
    main([str(run_dir), "--questions", str(QUESTIONS), *options])
    return run_dir / "interviews" / "default"


def _answers(folder):
    lines = (folder / "answers.jsonl").read_text().splitlines()
    return [Answer.model_validate_json(line) for line in lines]


def _files(folder):
    return {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_everybody_answers_everything_twice_and_the_run_is_untouched(run_dir):
    before = _files(run_dir)
    folder = _interview(run_dir)
    answers = _answers(folder)
    assert len(answers) == 2 * (PEOPLE * COUNT - 2)
    assert len({a.call_id for a in answers}) == len(answers)
    assert not [
        a for a in answers if (a.question_id, a.npc) == ("about_guard", "aldric")
    ]
    after = _files(run_dir)
    assert {path: after[path] for path in before} == before


def test_the_start_is_before_anything_happened(run_dir):
    config, _ = load_run_dir(run_dir)
    states = load_states(run_dir, config)
    start, end = states["start"], states["end"]
    kinds = {m.kind for npc in start.npcs.values() for m in npc.memories.entries}
    assert kinds == {"background"}
    assert all(not npc.plan for npc in start.npcs.values())
    assert (start.tick, end.tick) == (0, 23)
    assert all(npc.plan for npc in end.npcs.values())
    mara = end.npcs["mara"]
    saved = json.loads((run_dir / "snapshots" / "tick_00023.json").read_text())
    assert [m.id for m in mara.memories.entries] == [
        m["id"] for m in saved["npcs"]["mara"]["memories"]
    ]


def test_calls_are_complete_and_kept_apart_from_the_dataset(run_dir):
    folder = _interview(run_dir)
    lines = (folder / "calls.jsonl").read_text().splitlines()
    calls = [CallRecord.model_validate_json(line) for line in lines]
    assert {call.task for call in calls} == {"interview"}
    assert "interview" not in (run_dir / "calls.jsonl").read_text()
    call = next(c for c in calls if c.call_id == "interview-end-tom-about_guard")
    system, user = (message.content for message in call.messages)
    assert "What everybody knows: A sack of grain" in system
    assert user.endswith("The question: What do you think of Aldric?")
    assert "Your plan:" in user


def test_cited_memories_give_the_origin_of_an_answer(run_dir):
    answers = _answers(_interview(run_dir))
    mara = [a for a in answers if a.npc == "mara" and a.phase == "start"]
    assert all(a.because_memory_ids == ["m1"] for a in mara)
    assert all(a.seed_ids == ["seed_1"] for a in mara)
    pip = [a for a in answers if a.npc == "pip" and a.phase == "start"]
    assert all(a.seed_ids == a.exposed_seed_ids == [] for a in pip)


def test_unknown_memories_are_dropped_and_counted(run_dir, monkeypatch):
    text = (
        '{"answer": "Yes.", "emotion": "happy", "because_memory_ids": ["m1", "m999"]}'
    )

    async def complete(self, requests):
        return [LLMResponse(text=text) for _ in requests]

    monkeypatch.setattr(MockLLM, "complete", complete)
    answers = _answers(_interview(run_dir))
    assert all("m999" not in a.because_memory_ids for a in answers)
    assert all(a.dropped["unknown_memory"] >= 1 for a in answers)


def test_unusable_outputs_are_marked(run_dir, monkeypatch):
    async def complete(self, requests):
        return [LLMResponse(text="no") for _ in requests]

    monkeypatch.setattr(MockLLM, "complete", complete)
    folder = _interview(run_dir)
    assert not any(a.valid for a in _answers(folder))
    summary = json.loads((folder / "summary.json").read_text())
    assert summary["fallbacks"] == summary["answers"]
    assert summary["change"]["mean"] is None


def test_an_interrupted_interview_goes_on_without_paying_twice(run_dir, capsys):
    whole = shutil.copytree(run_dir, run_dir.parent / "whole")
    expected = _answers(_interview(whole))
    with pytest.raises(SystemExit, match="BudgetReached"):
        _interview(run_dir, "--max-tokens-total", "20000")
    folder = run_dir / "interviews" / "default"
    done = (folder / "calls.jsonl").read_text()
    assert done and not (folder / "answers.jsonl").exists()
    # A new limit is needed: what was spent still counts.
    assert _answers(_interview(run_dir, "--max-tokens-total", "900000")) == expected
    assert (folder / "calls.jsonl").read_text().startswith(done)


def test_complete_interviews_are_not_overwritten(run_dir):
    _interview(run_dir)
    with pytest.raises(SystemExit, match="complete"):
        _interview(run_dir)


def test_unfinished_runs_are_refused(run_dir):
    events = run_dir / "events.jsonl"
    events.write_text("".join(events.open().readlines()[:-1]))
    with pytest.raises(SystemExit, match="not a finished run"):
        _interview(run_dir)


@pytest.mark.parametrize(
    "items, message",
    [
        ([], "no question"),
        ([{"id": "a", "text": "x"}, {"id": "a", "text": "y"}], "duplicate"),
        ([{"id": "a", "text": "And {wizard}?"}], "wizard"),
        ([{"id": "a", "text": "x", "about": "wizard"}], "wizard"),
        ([{"id": "a/b", "text": "x"}], "pattern"),
    ],
)
def test_broken_questions_are_rejected(run_dir, tmp_path, items, message):
    path = tmp_path / "questions.yaml"
    path.write_text(yaml.safe_dump(items))
    config, _ = load_run_dir(run_dir)
    with pytest.raises(ValueError, match=message):
        load_questions(path, config)


def _answer(phase, text, valid=True, seeds=()):
    return Answer(
        phase=phase,
        npc="mara",
        question_id="q",
        question="How?",
        answer=text,
        emotion="happy",
        because_memory_ids=["m1"] if seeds else [],
        dropped={},
        seed_ids=list(seeds),
        exposed_seed_ids=[],
        valid=valid,
        call_id=f"{phase}-q",
    )


def test_metrics():
    answers = [
        _answer("start", "Quiet village"),
        _answer("end", "Quiet guard", seeds="s"),
    ]
    metrics = interview_metrics(answers)
    assert metrics["change"]["by_question"] == {"q": round(1 - 1 / 3, 3)}
    assert metrics["phases"]["start"]["cites_memories_share"] == 0
    assert metrics["phases"]["end"]["by_origin"]["seeded"] == 1


def test_report_shows_both_answers_side_by_side(config):
    answers = [_answer("start", "Fine | well"), _answer("end", "Bad\nday", seeds="s")]
    report = format_report(answers, config, "m")
    assert "| Mara | Fine \\| well *(happy)* | Bad day *(happy; m1)* |" in report

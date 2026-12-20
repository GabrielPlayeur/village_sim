"""Packing the evaluation runs into archives, and unpacking them."""

import importlib.util
import sys
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "scripts" / "runs_archive.py"
spec = importlib.util.spec_from_file_location("runs_archive", SCRIPT)
runs_archive = importlib.util.module_from_spec(spec)
sys.modules["runs_archive"] = runs_archive
spec.loader.exec_module(runs_archive)


def make_run(folder: Path, text: str = "{}\n") -> Path:
    (folder / "snapshots").mkdir(parents=True)
    (folder / "events.jsonl").write_text(text)
    (folder / "snapshots" / "start.json").write_text("{}")
    return folder


def test_runs_come_back_identical_after_a_round_trip(tmp_path):
    runs, archives = tmp_path / "runs", tmp_path / "archives"
    run = make_run(runs / "teacher" / "20261204-100000_a")
    (runs / "reports").mkdir()
    (runs / "reports" / "loss.json").write_text("[1]")
    before = {
        p.relative_to(runs): p.read_bytes() for p in runs.rglob("*") if p.is_file()
    }

    written = runs_archive.pack(runs, archives)
    assert sorted(p.relative_to(archives).as_posix() for p in written) == [
        "reports.tar.xz",
        "teacher/20261204-100000_a.tar.xz",
    ]
    for path in (run, runs / "reports"):
        for file in sorted(path.rglob("*"), reverse=True):
            file.unlink() if file.is_file() else file.rmdir()
        path.rmdir()
    created = runs_archive.unpack(runs, archives)

    after = {
        p.relative_to(runs): p.read_bytes() for p in runs.rglob("*") if p.is_file()
    }
    assert len(created) == 2 and after == before


def test_existing_archives_and_folders_are_left_alone(tmp_path):
    runs, archives = tmp_path / "runs", tmp_path / "archives"
    run = make_run(runs / "m" / "20261204-100000_a")

    assert len(runs_archive.pack(runs, archives)) == 1
    (run / "events.jsonl").write_text("changed\n")
    assert runs_archive.pack(runs, archives) == []  # new runs only
    assert runs_archive.unpack(runs, archives) == []  # the folder exists
    assert (run / "events.jsonl").read_text() == "changed\n"
    assert len(runs_archive.unpack(runs, archives, force=True)) == 1
    assert (run / "events.jsonl").read_text() == "{}\n"


def test_pilot_runs_are_not_archived(tmp_path):
    """Only runs/eval/ is packed: a pilot folder is never in it."""
    assert runs_archive.RUNS.parts[-2:] == ("runs", "eval")
    assert runs_archive.ARCHIVES.parts[-2:] == ("archives", "eval")

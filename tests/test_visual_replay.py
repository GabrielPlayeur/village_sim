"""The graphic replay: it starts on any run, and odd events do not crash it."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("pygame")
pytest.importorskip("pytmx")

VIEWER = Path(__file__).parent.parent / "src" / "village" / "visual_replay"

# Starts loop.py as the command line does, and closes the window at the first frame.
ONE_FRAME = """
import runpy, sys
import pygame
pygame.event.get = lambda *a, **k: [pygame.event.Event(pygame.QUIT)]
sys.argv = sys.argv[1:]
sys.path.insert(0, {viewer!r})
runpy.run_path(sys.argv[0], run_name="__main__")
""".format(viewer=str(VIEWER))


def write_run(folder: Path, *lines: str, to=("berenice",)) -> Path:
    """A run folder where Eustace says each of the lines (to=() means to everyone)."""
    npcs = {
        "eustace": {"role": "guard", "home": "guard_post"},
        "berenice": {"role": "baker", "home": "bakery"},
    }
    positions = {"eustace": "guard_post", "berenice": "bakery"}
    events = [
        ("run_started", list(npcs), {"npcs": npcs}),
        (
            "tick_started",
            list(npcs),
            {"day": 1, "time_of_day": "morning", "positions": positions},
        ),
    ]
    for text in lines:
        utterance = {
            "text": text,
            "emotion": "neutral",
            "whisper": False,
            "location": "bakery",
            "noticed_by": [],
            "conversation_id": "conv_1",
        }
        events.append(("utterance", ["eustace", *to], utterance))
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "events.jsonl", "w", encoding="utf-8") as f:
        for seq, (kind, actors, payload) in enumerate(events):
            event = dict(seq=seq, tick=0, type=kind, actors=actors, payload=payload)
            f.write(json.dumps(event) + "\n")
    return folder


def start_viewer(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}
    return subprocess.run(
        [sys.executable, "-c", ONE_FRAME, str(VIEWER / "loop.py"), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.mark.parametrize("given", ["folder", "events file"])
def test_viewer_opens_the_run_given_on_the_command_line(tmp_path, given):
    run = write_run(tmp_path / "run", "Good morning.")
    path = run if given == "folder" else run / "events.jsonl"

    result = start_viewer(tmp_path, str(path))  # not from the project root

    assert result.returncode == 0, result.stderr


def test_viewer_without_a_run_opens_the_run_list(tmp_path):
    result = start_viewer(tmp_path)

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("args", [["no/such/run"], ["a", "b"]])
def test_viewer_given_no_such_run_says_how_to_start_it(tmp_path, args):
    result = start_viewer(tmp_path, *args)

    assert result.returncode != 0
    assert "usage:" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("empty", ["", "   "])
def test_an_empty_line_does_not_crash_the_replay(tmp_path, monkeypatch, empty):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.syspath_prepend(str(VIEWER))
    import pygame
    from dialogue import MessageLog
    from replay import Replay

    pygame.init()
    pygame.display.set_mode((10, 10))
    run = write_run(tmp_path / "run", empty, to=())
    replay = Replay(run / "events.jsonl", walk_animations={}, log=MessageLog())

    replay.forward()  # to the step where the line is said

    assert replay.chars["eustace"].speech is not None

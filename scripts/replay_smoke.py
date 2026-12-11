"""Play every presented run in the graphic replay, without a window, and report what breaks.

Example:
  SDL_VIDEODRIVER=dummy python scripts/replay_smoke.py
  SDL_VIDEODRIVER=dummy python scripts/replay_smoke.py docs/weekend/eval/teacher

For each run: open it, open the tips, step to the end pressing S on every line, open the
villager sheets (every tab) and the thought cards on every 10th step, then step back to the
start. Prints one line per problem and "runs N, steps M, problems K"; exits 1 on a problem.
"""

import argparse
import os
import sys
import traceback
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "village" / "visual_replay"))

import pygame  # noqa: E402

DEFAULT = ROOT / "docs" / "weekend" / "eval"


def press(app, key):
    app.handle(pygame.event.Event(pygame.KEYDOWN, key=key))
    frame(app)


def click(app, pos):
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        app.handle(pygame.event.Event(kind, pos=pos, button=1))
    frame(app)


def frame(app, dt=0.016):
    app.update(dt)
    app.draw()


def screen_rect(app):
    return app.screen.get_rect()


def look_around(app):
    """Every villager's thought card and sheet, every tab of it."""
    view = app.view
    for character in view.replay.characters:
        rect = character.marker_rect(view.camera)
        if not (rect is not None and screen_rect(app).collidepoint(rect.center)):
            rect = None
        if rect is not None and not view.over_controls(rect.center) and view.marker_at(rect.center):
            click(app, rect.center)
            if view.card is None:
                raise AssertionError(f"no thought card for {character.name}")
            press(app, pygame.K_ESCAPE)
        body = character.hitbox(view.camera).center
        if not screen_rect(app).collidepoint(body) or view.over_controls(body):
            continue
        click(app, body)
        if view.sheet is not None:
            for button in list(view.sheet.tabs.values()):
                click(app, button.rect.center)
            press(app, pygame.K_ESCAPE)
    if view.pause is not None:
        press(app, pygame.K_ESCAPE)


def play(app):
    """Returns the number of steps of the run."""
    view = app.view
    replay = view.replay
    last = len(replay.story.steps) - 1
    press(app, pygame.K_h)
    press(app, pygame.K_h)
    while replay.idx < last:
        if replay.idx % 10 == 0:
            look_around(app)
        if replay.step.kind == "line":
            press(app, pygame.K_s)
        before = replay.idx
        for _ in range(3):
            press(app, pygame.K_RIGHT)
            if replay.idx != before:
                break
        else:
            if replay.idx != last:
                raise AssertionError(f"stuck on step {replay.idx}")
    while replay.idx > 0:
        before = replay.idx
        press(app, pygame.K_LEFT)
        if replay.idx != before - 1:
            raise AssertionError(f"Left went from {before} to {replay.idx}")
    return last + 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", nargs="?", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)

    from loop import SIZE, App
    from run_data import read_run

    pygame.init()
    screen = pygame.display.set_mode(SIZE)
    runs = sorted(p.parent for p in args.root.rglob("events.jsonl"))
    steps, problems = 0, []
    for folder in runs:
        name = f"{folder.parent.name}/{folder.name}"
        try:
            app = App(screen, roots=[], run=folder)
            if not hasattr(app.view, "replay"):
                raise AssertionError(getattr(app.view, "error", "did not open"))
            steps += play(app)
        except Exception as error:  # report every run, keep going
            where = traceback.extract_tb(error.__traceback__)[-1]
            problem = f"{name}: {error!r} ({Path(where.filename).name}:{where.lineno})"
            problems.append(problem)
            print(problem, flush=True)
    print(f"runs {len(runs)}, steps {steps}, problems {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

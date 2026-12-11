"""The screens of the graphic replay, driven with clicks and keys."""

from pathlib import Path

import pytest
from replay_run import make_run

pygame = pytest.importorskip("pygame")
pytest.importorskip("pytmx")

VIEWER = Path(__file__).parent.parent / "src" / "village" / "visual_replay"


@pytest.fixture(autouse=True)
def window(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.syspath_prepend(str(VIEWER))
    pygame.init()
    return pygame.display.set_mode((1200, 900))


@pytest.fixture
def runs(tmp_path):
    """Two runs, the newest first in the list."""
    older = make_run(tmp_path / "runs" / "20261201-100000_old")
    newer = make_run(tmp_path / "runs" / "20261204-100000_new")
    return [newer, older]


def start(window, tmp_path, run=None):
    from loop import App

    app = App(window, [tmp_path / "runs"], run=run)
    frame(app)
    return app


def frame(app, dt=0.016):
    app.update(dt)
    app.draw()


def press(app, key):
    app.handle(pygame.event.Event(pygame.KEYDOWN, key=key))
    frame(app)


def click(app, pos):
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        app.handle(pygame.event.Event(kind, pos=pos, button=1))
    frame(app)


def click_villager(app, npc):
    character = app.view.replay.chars[npc]
    click(app, character.hitbox(app.view.camera).center)


def in_list(app):
    from run_menu import RunMenu

    return isinstance(app.view, RunMenu)


# ------------------------------------------------------------------ run list


def test_without_a_run_the_viewer_lists_them(window, tmp_path, runs):
    app = start(window, tmp_path)

    assert in_list(app)
    assert [r.path for r in app.view.runs] == runs


def test_arrows_choose_and_enter_opens(window, tmp_path, runs):
    app = start(window, tmp_path)

    press(app, pygame.K_DOWN)
    press(app, pygame.K_RETURN)

    assert app.view.run.path == runs[1]


def test_a_click_selects_and_the_button_opens(window, tmp_path, runs):
    app = start(window, tmp_path)

    click(app, app.view.row_rect(1).center)
    click(app, app.view.start_button.rect.center)

    assert app.view.run.path == runs[1]


def test_the_list_scrolls_to_the_selection(window, tmp_path):
    for i in range(30):
        make_run(tmp_path / "runs" / f"20261201-1000{i:02d}_run")
    app = start(window, tmp_path)

    press(app, pygame.K_END)

    assert app.view.selected == 29
    assert app.view.list_rect.contains(app.view.row_rect(29))


@pytest.mark.parametrize("content", ["", "{broken\n"])
def test_a_run_that_cannot_be_read_leaves_a_message(window, tmp_path, content):
    broken = make_run(tmp_path / "runs" / "broken")
    (broken / "events.jsonl").write_text(content)
    app = start(window, tmp_path)

    press(app, pygame.K_RETURN)

    assert in_list(app)
    assert "broken" in app.view.error


def test_a_run_being_written_opens(window, tmp_path):
    run = make_run(tmp_path / "runs" / "live", summary=False)
    with open(run / "events.jsonl", "a") as f:
        f.write('{"seq": 99, "tick": 8, "ty')  # half a line
    app = start(window, tmp_path)

    press(app, pygame.K_RETURN)

    assert app.view.run.path == run


def test_with_no_runs_the_keys_do_nothing(window, tmp_path):
    app = start(window, tmp_path)

    for key in (pygame.K_DOWN, pygame.K_END, pygame.K_RETURN):
        press(app, key)
    click(app, app.view.start_button.rect.center)

    assert in_list(app) and app.running


# ------------------------------------------------------------------ pause menu


def test_escape_pauses_and_resumes(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])

    press(app, pygame.K_ESCAPE)
    assert app.view.pause is not None
    press(app, pygame.K_ESCAPE)

    assert app.view.pause is None and app.running


def test_nothing_moves_while_paused(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    app.view.replay.auto = True
    press(app, pygame.K_ESCAPE)

    frame(app, dt=100)
    press(app, pygame.K_RIGHT)

    assert app.view.replay.idx == 0


def test_run_information_and_back(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    press(app, pygame.K_ESCAPE)

    click(app, app.view.pause.buttons["info"].rect.center)
    assert app.view.pause.page == "info"
    click(app, app.view.pause.back_button.rect.center)

    assert app.view.pause.page == "menu"


def test_changing_run_goes_back_to_the_list(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[1])
    press(app, pygame.K_ESCAPE)

    click(app, app.view.pause.buttons["runs"].rect.center)

    assert in_list(app)
    assert app.view.selected == 1  # the run just left


@pytest.mark.parametrize(
    "button, still_running", [("resume", True), ("quit", False)]
)
def test_resume_and_quit_buttons(window, tmp_path, runs, button, still_running):
    app = start(window, tmp_path, run=runs[0])
    press(app, pygame.K_ESCAPE)

    click(app, app.view.pause.buttons[button].rect.center)

    assert app.running is still_running


# ------------------------------------------------------------------ character sheet


def test_clicking_a_villager_opens_their_sheet(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])

    click_villager(app, "eustace")

    assert app.view.sheet.npc == "eustace"
    assert app.view.sheet.tab == "profile"


def test_sheet_tabs_and_close_cross(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    click_villager(app, "eustace")

    click(app, app.view.sheet.tabs["memory"].rect.center)
    assert app.view.sheet.tab == "memory"
    click(app, app.view.sheet.close_button.rect.center)

    assert app.view.sheet is None


def test_escape_closes_the_sheet_before_pausing(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    click_villager(app, "eustace")

    press(app, pygame.K_ESCAPE)

    assert app.view.sheet is None and app.view.pause is None


def test_the_sheet_follows_the_moment_shown(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    click_villager(app, "eustace")
    assert app.view.sheet.relations[-1] == ("Hamon Fairchild", -2)

    press(app, pygame.K_RIGHT)
    assert app.view.sheet.relations[-1] == ("Hamon Fairchild", -4)
    press(app, pygame.K_LEFT)

    assert app.view.sheet.relations[-1] == ("Hamon Fairchild", -2)


def test_auto_play_waits_while_a_sheet_is_open(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    app.view.replay.auto = True
    click_villager(app, "eustace")

    frame(app, dt=100)

    assert app.view.replay.idx == 0


def test_a_villager_without_memories_can_be_opened(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    click_villager(app, "hamon")

    click(app, app.view.sheet.tabs["memory"].rect.center)

    assert app.view.sheet.memories == []


def test_stepping_back_twice_in_one_frame(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    press(app, pygame.K_RIGHT)
    press(app, pygame.K_RIGHT)  # Eustace starts walking to the tavern
    assert app.view.replay.chars["eustace"].moving

    app.view.replay.back()
    app.view.replay.back()

    assert app.view.replay.idx == 0


# ------------------------------------------------------------------ drawing helpers


@pytest.mark.parametrize(
    "affinity, full, broken", [(4, 4, 0), (0, 0, 0), (-3, 0, 3), (5, 5, 0)]
)
def test_hearts(affinity, full, broken):
    from ui import hearts

    states = hearts(affinity)

    assert len(states) == 5
    assert (states.count("full"), states.count("broken")) == (full, broken)


def test_long_text_is_wrapped_and_cut(window):
    from speech import get_font
    from ui import fit_lines

    font = get_font(22)
    text = "word " * 200 + "x" * 300

    lines = fit_lines(text, font, 200, max_lines=3)
    unbroken = fit_lines("x" * 300, font, 200, max_lines=20)

    assert len(lines) == 3 and lines[-1].endswith("...")
    assert "".join(unbroken) == "x" * 300
    assert all(font.size(line)[0] <= 200 for line in lines + unbroken)

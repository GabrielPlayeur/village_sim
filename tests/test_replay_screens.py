"""The screens of the graphic replay, driven with clicks and keys."""

from dataclasses import replace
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


def next_step(app):
    """Press Right until the step changes (Right first completes a line being typed)."""
    replay = app.view.replay
    before = replay.idx
    for _ in range(5):
        press(app, pygame.K_RIGHT)
        if replay.idx != before:
            return
    raise AssertionError("Right does not move on")


def goto(app, wanted, what):
    replay = app.view.replay
    for _ in range(300):
        if wanted(replay):
            return
        next_step(app)
    raise AssertionError(f"{what} never shown")


def goto_tick(app, tick):
    """Step until the moment shown is that tick (back first if it is behind)."""
    replay = app.view.replay
    while replay.moment.tick > tick:
        press(app, pygame.K_LEFT)
    goto(app, lambda r: r.moment.tick == tick, f"tick {tick}")


def goto_line(app, tick, conversation, line):
    goto(
        app,
        lambda r: r.step.kind == "line"
        and r.moment.tick == tick
        and (r.step.conversation, r.step.line) == (conversation, line),
        f"line {conversation}/{line} of tick {tick}",
    )


def goto_kind(app, kind):
    goto(app, lambda r: r.step.kind == kind, f"a {kind} step")


def settle(app):
    """Let every walk end."""
    for _ in range(400):
        if not app.view.replay.walking():
            return
        frame(app, 0.05)


def snapshot(replay):
    return (
        replay.idx,
        {
            n: (c.in_house, c.pose, c.marker, c.speech is not None)
            for n, c in replay.chars.items()
        },
    )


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


def type_text(app, text):
    for letter in text:
        app.handle(pygame.event.Event(pygame.KEYDOWN, key=ord(letter), unicode=letter))
    frame(app)


@pytest.fixture
def mixed_runs(tmp_path):
    """Three runs: two scenarios, two models, one of them not finished."""
    import json

    def run(name, scenario, model, seed, finished=True):
        folder = make_run(tmp_path / "runs" / name, summary=finished)
        config = json.loads((folder / "config.json").read_text())
        config["scenario"] |= {"name": scenario, "seed": seed}
        (folder / "config.json").write_text(json.dumps(config))
        tasks = {"decide": {"model": f"lab/{model}"}}
        (folder / "run.json").write_text(json.dumps({"tasks": tasks}))
        return folder

    return [
        run("20261203-100000_a", "festival_2", "qwen", 7),
        run("20261202-100000_b", "missing_coin_101", "qwen", 101, finished=False),
        run("20261201-100000_c", "missing_coin_101", "deepseek", 102),
    ]


def shown(app):
    return [r.path.name[16:] for r in app.view.runs]


def test_typing_searches_scenario_model_seed_and_villagers(window, tmp_path, mixed_runs):
    app = start(window, tmp_path)

    type_text(app, "coin")
    assert shown(app) == ["b", "c"]
    type_text(app, " deep")  # every word must match
    assert shown(app) == ["c"]
    press(app, pygame.K_ESCAPE)  # clears the search first
    assert shown(app) == ["a", "b", "c"] and app.running
    type_text(app, "seed 7")
    assert shown(app) == ["a"]
    press(app, pygame.K_BACKSPACE)
    assert app.view.query == "seed "
    press(app, pygame.K_ESCAPE)
    type_text(app, "hamon tavern")  # a villager's name and job: every run has him
    assert shown(app) == ["a", "b", "c"]
    type_text(app, " deepseek")
    assert shown(app) == ["c"]


def pick(app, button, option):
    """Opens a drop-down list and clicks one of its options."""
    click(app, button.rect.center)
    assert button.open
    click(app, button.option_rect(button.options.index(option)).center)
    assert not button.open


def test_filters_are_drop_down_lists_that_combine(window, tmp_path, mixed_runs):
    app = start(window, tmp_path)
    scenario, model, status = app.view.filters

    assert scenario.options == [None, "festival_2", "missing_coin_101"]
    assert shown(app) == ["a", "b", "c"]  # opening a list filters nothing
    pick(app, scenario, "missing_coin_101")
    assert shown(app) == ["b", "c"]
    pick(app, model, "qwen")
    assert shown(app) == ["b"]
    pick(app, status, "finished")
    assert shown(app) == []
    click(app, app.view.reset_button.rect.center)

    assert shown(app) == ["a", "b", "c"]
    assert [b.value for b in app.view.filters] == [None, None, None]


def test_choosing_all_removes_a_filter(window, tmp_path, mixed_runs):
    app = start(window, tmp_path)
    status = app.view.filters[2]

    pick(app, status, "unfinished")
    assert shown(app) == ["b"]
    pick(app, status, None)

    assert shown(app) == ["a", "b", "c"]


def test_a_click_elsewhere_or_escape_closes_a_list_without_choosing(window, tmp_path, mixed_runs):
    app = start(window, tmp_path)
    model = app.view.filters[1]

    click(app, model.rect.center)
    click(app, app.view.detail_rect.center)
    assert not model.open and model.value is None
    assert app.view.selected == 0  # the click did not reach the list either

    click(app, model.rect.center)
    press(app, pygame.K_ESCAPE)

    assert not model.open and app.running


def test_only_one_list_is_open_at_a_time(window, tmp_path, mixed_runs):
    app = start(window, tmp_path)
    scenario, model, _ = app.view.filters

    click(app, scenario.rect.center)
    click(app, model.rect.center)

    assert model.open and not scenario.open


def test_a_long_list_scrolls(window, tmp_path):
    for i in range(20):
        make_run(tmp_path / "runs" / f"20261201-1000{i:02d}_run")
    app = start(window, tmp_path)
    app.view.filters[1].options = [None] + [f"model{i}" for i in range(20)]
    model = app.view.filters[1]

    click(app, model.rect.center)
    app.handle(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-100))
    frame(app)

    assert model.first == len(model.options) - model.rows
    assert model.menu_rect.bottom < 900


def test_the_list_keeps_the_chosen_run_when_it_is_still_listed(window, tmp_path, mixed_runs):
    app = start(window, tmp_path)
    press(app, pygame.K_END)  # run c

    type_text(app, "deepseek")
    assert shown(app) == ["c"]
    press(app, pygame.K_RETURN)

    assert app.view.run.path == mixed_runs[2]


def test_nothing_listed_means_nothing_to_open(window, tmp_path, mixed_runs):
    app = start(window, tmp_path)

    type_text(app, "zzzz")
    press(app, pygame.K_RETURN)
    click(app, app.view.start_button.rect.center)

    assert in_list(app) and shown(app) == []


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


def test_the_profile_tells_the_story_routine_goals_and_secret(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    click_villager(app, "eustace")
    sheet = app.view.sheet

    frame(app)

    assert sheet.profile.secret == "He once took a bribe."
    assert sheet.profile.goals == ("Find the thief.", "Earn a captain's rank.")
    assert sheet.profile_max == 0  # short enough to fit


def test_the_profile_scrolls_with_the_wheel(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    click_villager(app, "eustace")
    sheet = app.view.sheet
    sheet.profile = replace(sheet.profile, backstory="A long, long story. " * 60)
    frame(app)
    assert sheet.profile_max > 0

    sheet.scroll_by(-100)
    frame(app)
    assert sheet.profile_scroll == sheet.profile_max
    sheet.scroll_by(100)

    assert sheet.profile_scroll == 0


def test_the_sheet_follows_the_moment_shown(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    click_villager(app, "eustace")
    assert app.view.sheet.relations[-1] == ("Hamon Fairchild", -2)

    goto_tick(app, 5)
    assert app.view.sheet.relations[-1] == ("Hamon Fairchild", -4)
    goto_tick(app, 0)

    assert app.view.sheet.relations[-1] == ("Hamon Fairchild", -2)


def test_auto_play_waits_while_a_sheet_is_open(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    app.view.replay.auto = True
    click_villager(app, "eustace")

    frame(app, dt=100)

    assert app.view.replay.idx == 0


def test_today_tab_lists_the_day_actions(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_tick(app, 3)
    settle(app)
    click_villager(app, "hamon")
    click(app, app.view.sheet.tabs["today"].rect.center)
    assert app.view.sheet.tab == "today"
    assert [a.verb for a in app.view.sheet.today] == ["wiping the tables"]


def test_today_tab_follows_the_moment_shown(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    click_villager(app, "hamon")
    click(app, app.view.sheet.tabs["today"].rect.center)
    assert app.view.sheet.today == []
    goto_tick(app, 2)
    assert [a.verb for a in app.view.sheet.today] == ["wiping the tables"]


def test_a_villager_without_memories_can_be_opened(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    click_villager(app, "hamon")

    click(app, app.view.sheet.tabs["memory"].rect.center)

    assert app.view.sheet.memories == []


def test_stepping_back_twice_in_one_frame(window, tmp_path, runs):
    app = start(window, tmp_path, run=runs[0])
    goto_tick(app, 7)  # Eustace starts walking to the tavern
    assert app.view.replay.chars["eustace"].moving
    shown = app.view.replay.idx

    app.view.replay.back()
    app.view.replay.back()

    assert app.view.replay.idx == shown - 2


# ------------------------------------------------------------------ one conversation at a time


def test_back_and_forth_show_the_same_step(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    replay = app.view.replay
    seen = []
    for _ in range(len(replay.story.steps) - 1):
        settle(app)
        seen.append(snapshot(replay))
        next_step(app)
    for expected in reversed(seen):
        press(app, pygame.K_LEFT)
        assert snapshot(replay) == expected


def test_s_skips_to_the_end_of_the_conversation(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    replay = app.view.replay
    goto_kind(app, "line")
    press(app, pygame.K_s)
    assert replay.idx == replay.story.conversation_end(replay.idx)
    assert replay.summary == "Eustace warned Berenice about the rain."
    next_step(app)
    assert replay.summary is None


def test_skip_without_summary_keeps_the_last_line(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    replay = app.view.replay
    goto_line(app, tick=2, conversation=1, line=0)  # Hamon's speech: no summary
    press(app, pygame.K_s)
    assert replay.summary is None and replay.line.text == "Fresh ale tonight!"


def test_s_does_nothing_outside_a_conversation(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    before = app.view.replay.idx
    press(app, pygame.K_s)
    assert app.view.replay.idx == before


def test_only_the_speaker_has_a_bubble(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_line(app, tick=2, conversation=0, line=1)
    talking = {n for n, c in app.view.replay.chars.items() if c.speech}
    assert talking == {"berenice"}


def test_poses_and_markers_come_from_the_moment(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_tick(app, 2)
    settle(app)
    hamon = app.view.replay.chars["hamon"]
    assert hamon.pose == "work" and hamon.marker == "work"


def test_fast_auto_play_reaches_the_end(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    press(app, pygame.K_SPACE)
    for _ in range(4):
        press(app, pygame.K_PLUS)
    for _ in range(3000):
        frame(app, 0.05)
    assert app.view.replay.idx == len(app.view.replay.story.steps) - 1


def test_the_camera_goes_to_a_conversation_off_screen(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    view = app.view
    view.camera.zoom_at((0, 0), 4)  # zoomed in on the top-left corner: the bakery is off screen
    goto_line(app, tick=2, conversation=0, line=0)
    for _ in range(200):
        frame(app, 0.05)
    from Character import HOUSE_EXITS

    sx, sy = view.camera.world_to_screen(HOUSE_EXITS["bakery"])
    assert 0 <= sx <= 1200 and 0 <= sy <= 900


# ------------------------------------------------------------------ life in the village


def test_only_idle_villagers_stroll(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_tick(app, 2)
    settle(app)
    chars = app.view.replay.chars
    assert not chars["eustace"].stroll  # talking
    assert not chars["hamon"].stroll  # working
    goto_tick(app, 7)
    settle(app)
    assert chars["berenice"].stroll  # nothing to do at tick 7
    assert not chars["hamon"].stroll  # asleep


def test_speaker_and_listener_face_each_other(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_line(app, tick=2, conversation=0, line=0)
    chars = app.view.replay.chars
    assert chars["eustace"].facing == (2, True)  # the baker's spot is left of the guard's
    assert chars["berenice"].facing == (2, False)


def test_strolling_does_not_hold_auto_play(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_tick(app, 7)
    settle(app)
    for _ in range(100):
        frame(app, 0.1)
    assert not app.view.replay.walking()


# ------------------------------------------------------------------ banners and cards


def test_overhearing_is_told_in_the_box_not_by_an_icon(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_line(app, tick=2, conversation=0, line=0)
    assert app.view.replay.chars["hamon"].marker == "work"  # what he is doing, no ear
    assert app.view.dialogue.overheard == "Overheard by Hamon Fairchild"


def test_end_of_day_card_on_the_recap_step(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_kind(app, "recap")
    assert app.view.recap_card is not None
    assert app.view.recap_card.changes[0].note == "He hides something."
    next_step(app)
    assert app.view.recap_card.changes[0].note == "He warned me about the rain."
    next_step(app)
    assert app.view.recap_card is None


def test_banner_on_announcement(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_tick(app, 3)
    assert app.view.banner.texts == ["The festival begins."]
    goto_tick(app, 5)
    assert app.view.banner.texts == ["Nobody kept watch on the road."]


def test_the_starting_facts_on_the_first_step(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    assert app.view.intro_card.facts == ["The common coin is kept at the tavern."]
    next_step(app)
    assert app.view.intro_card is None


# ------------------------------------------------------------------ timeline and night


def test_t_shows_the_timeline_and_a_click_jumps(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    view = app.view
    press(app, pygame.K_t)
    assert view.timeline.visible
    x = view.timeline.rect.right - 2
    click(app, (x, view.timeline.rect.centery))
    assert view.replay.step.moment == len(view.replay.story.moments) - 1
    assert view.replay.step.kind == "tick"


def test_the_timeline_is_hidden_by_default(window, tmp_path, runs):
    assert not start(window, tmp_path, runs[0]).view.timeline.visible


def test_the_timeline_lifts_the_dialogue_box(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_line(app, tick=2, conversation=0, line=0)
    press(app, pygame.K_t)
    assert app.view.dialogue.rect.bottom <= app.view.timeline.rect.top


def test_a_click_on_the_timeline_start_goes_back(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_tick(app, 5)
    press(app, pygame.K_t)
    rect = app.view.timeline.rect
    click(app, (rect.left + 1, rect.centery))
    assert app.view.replay.idx == 0


def test_windows_are_lit_at_night_where_someone_is(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    replay = app.view.replay
    assert replay.lit_buildings() == set()
    replay.moment.period = "night"
    assert replay.lit_buildings() == {"guard_post", "bakery", "tavern"}
    frame(app)


# ------------------------------------------------------------------ dialogue box


def test_the_line_types_out_then_right_moves_on(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    replay = app.view.replay
    while replay.step.kind != "line":
        press(app, pygame.K_RIGHT)
    box = app.view.dialogue
    assert not box.done
    idx = replay.idx
    press(app, pygame.K_RIGHT)
    assert box.done and replay.idx == idx
    press(app, pygame.K_RIGHT)
    assert replay.idx == idx + 1


def test_the_whole_line_is_shown(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_line(app, tick=2, conversation=0, line=1)
    box = app.view.dialogue
    box.complete()
    assert box.typed == len("Rain would spoil the bread.")
    assert box.text == "Rain would spoil the bread."


def test_the_line_types_by_itself(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_line(app, tick=2, conversation=0, line=0)
    for _ in range(60):
        frame(app, 0.05)
    assert app.view.dialogue.done


def test_skip_button_shows_the_summary(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_line(app, tick=2, conversation=0, line=0)
    box = app.view.dialogue
    click(app, box.skip_button.rect.center)
    assert app.view.replay.summary == "Eustace warned Berenice about the rain."
    assert box.text == "Eustace warned Berenice about the rain."


def test_the_box_shows_who_speaks_to_whom(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_line(app, tick=2, conversation=0, line=0)
    box = app.view.dialogue
    assert box.head == "Eustace Fletcher \u00b7 Guard to Berenice Ravenscroft"
    assert box.overheard == "Overheard by Hamon Fairchild"
    assert box.counter == "1 / 2"
    goto_line(app, tick=2, conversation=1, line=0)
    assert box.head.endswith(" to everyone")


def test_the_box_is_hidden_outside_a_conversation(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    assert not app.view.dialogue.visible


# ------------------------------------------------------------------ thought card


def open_card(app, npc="hamon", tick=2):
    view = app.view
    goto_tick(app, tick)
    settle(app)
    click(app, view.replay.chars[npc].marker_rect(view.camera).center)


def test_marker_click_opens_the_thought_not_the_sheet(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    view = app.view
    open_card(app)
    assert view.card is not None and view.sheet is None
    assert view.card.action.thought == "The tables are sticky."
    assert view.card.title == "Hamon \u00b7 Tavern keeper \u2014 wiping the tables"


def test_the_body_still_opens_the_sheet(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_tick(app, 2)
    settle(app)
    click_villager(app, "hamon")
    assert app.view.sheet is not None and app.view.card is None


def test_escape_closes_the_card_first(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    open_card(app)
    press(app, pygame.K_ESCAPE)
    assert app.view.card is None and app.view.pause is None


def test_a_click_elsewhere_closes_the_card(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    open_card(app)
    click(app, (600, 450))
    assert app.view.card is None


def test_auto_play_waits_while_a_card_is_open(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    open_card(app)
    shown = app.view.replay.idx
    app.view.replay.auto = True

    frame(app, dt=100)

    assert app.view.replay.idx == shown


# ------------------------------------------------------------------ clock and tips


@pytest.mark.parametrize("tick, angle", [(6, 0.0), (18, 180.0), (0, 270.0), (12, 90.0)])
def test_the_sun_is_on_top_at_noon(tick, angle):
    import clock

    assert clock.sky_angle(tick, 24) == pytest.approx(angle)


def test_the_clock_draws_and_gives_its_rect(window):
    import clock

    rect = clock.draw_clock(window, (10, 10), 8, 24, 2, True, 4)
    assert rect.width >= 96 and rect.topleft == (10, 10)


def test_h_and_question_mark_open_the_tips(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    press(app, pygame.K_h)
    assert app.view.tips is not None
    press(app, pygame.K_h)
    assert app.view.tips is None
    click(app, app.view.tips_button.rect.center)
    assert app.view.tips is not None


def test_auto_play_waits_while_the_tips_are_open(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    app.view.replay.auto = True
    press(app, pygame.K_h)

    frame(app, dt=100)

    assert app.view.replay.idx == 0


# ------------------------------------------------------------------ English


def test_jobs_are_in_english():
    import ui

    assert ui.job("tavern_keeper") == "Tavern keeper"
    assert ui.job("baker") == "Baker"


def test_no_french_left_on_screen():
    """No string constant of the viewer (docstrings aside) has French letters or words."""
    import ast
    import re

    french = re.compile(
        r"[éèêàâçùûôîÉ]|\b(Jour|graine|Reprendre|Quitter|Aucun|Profil|ans)\b"
    )
    for path in VIEWER.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = {
            id(n.body[0].value)
            for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef))
            and n.body
            and isinstance(n.body[0], ast.Expr)
        }
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in docstrings
            ):
                assert not french.search(node.value), f"{path.name}: {node.value!r}"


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


def test_buttons_and_the_box_are_over_the_map(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    view = app.view
    assert view.over_controls(view.arrows[0].rect.center)
    assert not view.over_controls((600, 450))
    goto_line(app, tick=2, conversation=0, line=0)
    assert view.over_controls(view.dialogue.rect.center)


# ------------------------------------------------------------------ final review fixes


def test_a_long_finding_is_shown_whole_in_the_banner(window):
    from cards import Banner

    finding = "The box with the village's common coin is found empty at the tavern, " * 4
    banner = Banner([finding.strip()], (1200, 900))
    assert " ".join(banner.rows[0]) == finding.strip()


def test_a_long_day_end_is_split_into_cards_that_show_every_change(tmp_path):
    import json

    from replay_run import make_run
    from story import Story

    run = make_run(tmp_path / "run")
    changes = [{"npc": f"n{i}", "old": 0, "new": 1, "note": "x " * 100} for i in range(11)]
    with open(run / "events.jsonl", "a") as f:
        f.write(json.dumps(dict(seq=99, tick=7, type="reflect", actors=["hamon"],
                                payload={"opinion_changes": changes})) + "\n")
    story = Story(run)
    pages = [story.recap_of(s)[1] for s in story.steps if s.kind == "recap" and story.moments[s.moment].tick == 7]
    assert [len(p) for p in pages] == [5, 5, 1]


def test_two_moves_in_one_frame_leave_nobody_walking(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    replay = app.view.replay
    assert replay.moment.tick == 0
    replay.forward()  # tick 2: Eustace sets off for the bakery...
    replay.forward()  # ...and the conversation starts before any frame
    assert replay.step.kind == "line"
    eustace = replay.chars["eustace"]
    assert eustace.in_house[0] and not eustace.itinerary[0]


def test_the_today_tab_says_when_earlier_actions_do_not_fit(window, tmp_path, runs):
    from character_sheet import CharacterSheet
    from story import Action

    app = start(window, tmp_path, runs[0])
    view = app.view
    sheet = CharacterSheet(view.history, view.replay.story, "hamon", view.size, 3, "today")
    sheet.today = [Action("hamon", 8, f"task {i}", "thinking " * 30, None) for i in range(20)]
    sheet.draw(window)
    assert 0 < sheet.today_shown < 20
    sheet.scroll_by(-3)
    sheet.draw(window)
    assert sheet.today_first == 3


# ------------------------------------------------------------------ skipping and pausing


def past_the_day_end(replay):
    return replay.step.kind != "recap" and replay.moment.tick > 5


def test_s_skips_the_end_of_day(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_kind(app, "recap")
    press(app, pygame.K_s)
    assert past_the_day_end(app.view.replay)


def test_the_day_end_card_has_a_skip_button(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_kind(app, "recap")
    click(app, app.view.recap_card.skip_button.rect.center)
    assert past_the_day_end(app.view.replay)


def test_after_skip_continue_moves_on(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    replay = app.view.replay
    goto_line(app, tick=2, conversation=0, line=0)
    box = app.view.dialogue
    click(app, box.skip_button.rect.center)
    assert box.button.label == "Continue >>"
    end = replay.idx
    click(app, box.button.rect.center)
    assert replay.idx == end + 1 and replay.summary is None


def test_villagers_hold_still_while_paused(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_tick(app, 7)
    settle(app)
    berenice = app.view.replay.chars["berenice"]
    assert not app.view.replay.auto and berenice.stroll
    before = (berenice.pos.copy(), berenice.clock)
    for _ in range(200):
        frame(app, 0.1)
    assert (berenice.pos, berenice.clock) == before

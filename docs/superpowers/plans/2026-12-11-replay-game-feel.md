# Replay Game Feel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the graphic replay feel like a small game: English text, a day-night clock, animated
action poses, one conversation at a time in a dialogue box with Skip, the thought behind every action
one click away, villagers that breathe and stroll, and a few extras (ear, end-of-day card, banners,
timeline).

**Architecture:** A new pure-data module `story.py` reads a run folder and builds the list of
*moments* (ticks worth showing) and *steps* (tick / line / recap); it has no pygame and is tested
directly. `replay.py` becomes the bridge from a `Story` step to the characters on screen. New pygame
modules each draw one thing: `poses.py`, `icons.py`, `clock.py`, `tips.py`, `dialogue_box.py`,
`thought_card.py`, `cards.py` (intro and end-of-day), `timeline.py`.

**Tech Stack:** Python 3.12, pygame 2.6, pytmx; pytest headless (`SDL_VIDEODRIVER=dummy`).

**Spec:** `docs/superpowers/specs/2026-12-11-replay-game-feel-design.md` (pose draft and preview in
`docs/superpowers/specs/assets/`).

## Global Constraints

- All text the player sees is English. Code, comments and commits in English.
- No engine, prompt or run-file change; no new dependency.
- The screen state depends only on the step number (strolling, typing, Skip's summary and open cards
  are passing overlays).
- `ticks_per_day` from `config.json` → `scenario.settings.ticks_per_day`, default 24;
  `hour = (6 + tick % tpd * 24 // tpd) % 24`.
- One work pose for every job.
- Modules of `src/village/visual_replay/` import each other by bare name (`from story import Story`);
  tests put that folder on `sys.path` (see `tests/test_replay_screens.py`).
- Tests: `.venv/bin/python -m pytest -q` green at the end of every task. Commit only when the user
  has asked for it (CLAUDE.md): end each task with `git add` of its files and a commit if allowed,
  otherwise leave the changes staged and say so.

## Review Focus

1. The 36 weekend runs (`docs/weekend/eval/`, the ones to present) must open and play to the end;
   older runs are not a target. A conversation without a summary (7 % there: 1–2 turns ended by the
   speaker) and an action with `executed: null` or an unlisted `reason` must not break anything —
   pinned by Task 13's smoke test, `test_skip_without_summary_keeps_the_last_line` (Task 6) and
   `test_an_unlisted_reason_reads_as_words` (Task 2).
2. Stepping back over a Skip, a recap or a conversation change must show exactly what stepping
   forward showed — `test_back_and_forth_show_the_same_step` (Task 6).
3. Clicking where a marker and a villager overlap: the marker wins, the body opens the sheet —
   `test_marker_click_opens_the_thought_not_the_sheet` (Task 8).
4. Speed ×16 with auto mode: typing, camera pan and strolling must not skip steps or crash —
   `test_fast_auto_play_reaches_the_end` (Task 6).
5. A villager in a conversation never strolls; a villager with a pose never strolls —
   `test_only_idle_villagers_stroll` (Task 10).

---

### Task 1: English everywhere

**Files:**
- Modify: `src/village/visual_replay/ui.py`, `character_sheet.py`, `run_menu.py`, `pause_menu.py`,
  `loop.py`, `replay.py` (HUD strings only; the HUD itself is replaced in Task 4), `dialogue.py`
  (`Note.name`)
- Test: `tests/test_replay_screens.py`

**Interfaces:**
- Produces: `ui.JOBS` (replaces `JOBS_FR`): guard "Guard", farmer "Farmer", tavern_keeper
  "Tavern keeper", baker "Baker", apprentice "Apprentice", villager "Villager"; `ui.job(role)` unchanged.
  `character_sheet.KINDS` (replaces `KINDS_FR`): observation "seen", overheard "overheard", heard
  "heard", whispered "whispered", conversation "conversation", own_action "done", background "past",
  finding "finding". Tabs "Profile", "Memory". Age "· 43 years old". Empty states "No known
  relations.", "No memories yet.". `pause_menu`: buttons Resume / Run info / Run list / Quit, task
  names decide "decisions", speak "lines", reflect "reflections", summarize "summaries", labels Model,
  Scenario, Seed, Duration ("N simulated hours"), Status, Model calls, Started, Folder.
  `run_menu.STATUS` finished "finished", unfinished "unfinished"; "seed N"; hint "Up / Down: choose
  Enter: open    Escape: quit"; "No run found in runs/ or docs/weekend/eval/."; "No context
  recorded.". `loop`: "Cannot open {name}: {error!r}". `Note.name = "Narrator"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_jobs_are_in_english():
    import ui
    assert ui.job("tavern_keeper") == "Tavern keeper"
    assert ui.job("baker") == "Baker"


def test_no_french_left_on_screen():
    """No string constant of the viewer (docstrings aside) has French letters or words."""
    import ast, re
    french = re.compile(r"[éèêàâçùûôîÉ]|\b(Jour|graine|Reprendre|Quitter|Aucun|Profil|ans)\b")
    for path in VIEWER.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = {id(n.body[0].value) for n in ast.walk(tree)
                      if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef))
                      and n.body and isinstance(n.body[0], ast.Expr)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                assert not french.search(node.value), f"{path.name}: {node.value!r}"
```

- [ ] **Step 2: Run them, expect FAIL** — `.venv/bin/python -m pytest -q tests/test_replay_screens.py -k "english or french"`: `AttributeError`/assertion naming `ui.py: 'Fermier·ère'`.
- [ ] **Step 3: Translate the strings listed above**; French comments in files you touch become English.
- [ ] **Step 4: Run the whole suite, expect PASS** — fix any existing test asserting a French label.
- [ ] **Step 5: Commit** — `git commit -m "Graphic replay: every on-screen text in English"`

---

### Task 2: Story, the run as moments and steps

**Files:**
- Create: `src/village/visual_replay/story.py`
- Modify: `tests/replay_run.py` (richer events)
- Test: `tests/test_replay_story.py`

**Interfaces:**
- Consumes: `run_data.read_events(path)`, `run_data.read_json(path)`.
- Produces (all in `story.py`, no pygame import):

```python
def hour_of(tick: int, ticks_per_day: int = 24) -> int

@dataclass(frozen=True)
class Line:
    speaker: str; target: str | None; text: str
    kind: str                     # "talk" | "whisper" | "speech"
    emotion: str | None; noticed: tuple[str, ...]; overheard: tuple[str, ...]

@dataclass
class Conversation:
    location: str; participants: set[str]; lines: list[Line]; summary: str | None

@dataclass(frozen=True)
class Action:
    npc: str; hour: int; verb: str; thought: str; refused: str | None

@dataclass(frozen=True)
class Change:
    npc: str; other: str; old: int; new: int; note: str

@dataclass
class Moment:
    tick: int; day: int; hour: int; period: str
    targets: dict[str, str]       # where each villager is this tick
    poses: dict[str, str]         # npc -> work|craft|rest|think|leisure|sleep
    markers: dict[str, str]       # npc -> pose name | "walk" | "talk" | "duty" | "noticed"
    actions: dict[str, Action]    # what a click on the marker explains
    banners: list[str]
    conversations: list[Conversation]
    recap: list[Change]

@dataclass(frozen=True)
class Step:
    kind: str                     # "tick" | "line" | "recap"
    moment: int
    conversation: int | None = None
    line: int | None = None

class Story:
    def __init__(self, run_dir: Path): ...
    moments: list[Moment]; steps: list[Step]; facts: list[str]
    npcs: dict[str, dict]         # run_started payload["npcs"]
    names: dict[str, str]         # npc -> full name (config characters, else npc.capitalize())
    def conversation_end(self, index: int) -> int   # step index of the last line of that step's conversation; index itself for tick/recap steps
    def first_step(self, moment: int) -> int
    def actions_of(self, npc: str, tick: int) -> list[Action]   # that day's actions up to tick, newest first
```

Rules the code must follow (from the spec):
- Steps per moment: one `tick`, then every conversation's lines in the order the conversations started
  (all lines of the first, then all of the second), then one `recap` if the moment has `reflect` changes.
- An utterance without `conversation_id` is a conversation of its own (`kind="speech"`, target None).
- A pose lasts from that villager's `activity_started` (type `task` → `POSE_FOR_KIND[task_kind]`,
  `POSE_FOR_KIND = {"work": "work", "craft": "craft", "rest": "rest", "leisure": "leisure", "expression": "think"}`,
  unknown kind → work; type `sleep` → sleep) until their next `activity_ended`, `activity_interrupted`
  with `continued` false, or `activity_started`. `examined` gives `think` for that tick.
- Markers: pose if any; else "talk" if in a conversation of the moment; else "walk" if the target
  differs from the previous moment's; "duty" for `duty_neglected` and "noticed" for anyone in a line's
  `noticed` override the others.
- `actions[npc]`: the villager's last `action` of the tick (`verb` from `executed`, else `requested`);
  a pose that goes on from an earlier tick keeps the Action that started it. `refused` is
  `"Wanted to {verb of requested}, but {REASONS.get(reason, reason.replace('_', ' '))}."` for the
  tick's last non-executed action, when there is one.
- `verb`: go_to → "going to {location name}" (names from `run_started.locations`, e.g. "the bakery"),
  talk_to → "talking to {full name}", do_task → the task text, continue → "carrying on", otherwise the
  type with spaces. Sleep without an action: verb "sleeping", thought "Asleep for the night.".
- `REASONS`: drawn_into_conversation "was drawn into a conversation", invited "was invited to talk",
  taken_along "was taken along", target_busy "they were busy", target_not_here "they were not
  there", unknown_target "nobody by that name was around", already_here "was already there",
  companion_declined "the companion declined", companion_busy "the companion was busy",
  too_few_listeners "there were too few listeners", agreed "agreed to it".
- Banners: `announced.news`, `duty_neglected.text`, `"{Name} examines {thing}: {finding}"`.
- Moments without movement, pose change, conversation, banner or recap are left out.
- `facts` from `fact_given` (shown by the intro card of the first step).

- [ ] **Step 1: Extend `tests/replay_run.py` `events()`** with, at tick 2: `tick_started(2, eustace="bakery")`;
  an `action` of eustace (go_to, executed, location "bakery", thought "I must warn Berenice.");
  conversation `c1` at the bakery: eustace → berenice "Look at that sky." (emotion "curious",
  overheard_by ["hamon"]), berenice → eustace "Rain would spoil the bread."; `conversation_ended` c1
  with summary "Eustace warned Berenice about the rain."; a speech by hamon with no conversation_id
  "Fresh ale tonight!"; an `action` of hamon outcome "illegal", reason "unknown_target", requested
  talk_to "gosha"; then an `action` of hamon executed do_task "wiping the tables", thought "The
  tables are sticky."; `activity_started` hamon task kind "work" duration 3. At tick 3:
  `tick_started(3, eustace="bakery")` and `announced` "The festival begins.". At tick 5, before the
  existing sleep: `activity_ended` hamon task; `activity_started` hamon sleep; `duty_neglected` eustace
  "Nobody kept watch on the road.". `run_started` payload gets
  `locations = {"bakery": "the bakery", "tavern": "the Copper Kettle tavern", "guard_post": "the guard post"}`.
  Existing tests must still pass (relations and memories are untouched).

- [ ] **Step 2: Write the failing tests** in `tests/test_replay_story.py` (fixture `story` = `Story(make_run(tmp_path / "run"))`):

```python
@pytest.mark.parametrize("tick, tpd, hour", [(0, 24, 6), (18, 24, 0), (23, 24, 5), (25, 24, 7), (10, 48, 11)])
def test_hour_of(tick, tpd, hour):
    assert hour_of(tick, tpd) == hour

def test_conversations_play_one_after_the_other(story):
    kinds = [(s.kind, s.conversation, s.line) for s in story.steps if story.moments[s.moment].tick == 2]
    assert kinds == [("tick", None, None), ("line", 0, 0), ("line", 0, 1), ("line", 1, 0)]

def test_a_speech_is_a_conversation_of_its_own(story):
    speech = story.moments[1].conversations[1]
    assert speech.lines[0].kind == "speech" and speech.lines[0].target is None

def test_skip_target_is_the_last_line(story):
    first_line = story.first_step(1) + 1
    assert story.conversation_end(first_line) == first_line + 1
    assert story.moments[1].conversations[0].summary == "Eustace warned Berenice about the rain."

def test_a_pose_lasts_until_the_activity_ends(story):
    by_tick = {m.tick: m for m in story.moments}
    assert by_tick[2].poses["hamon"] == "work"
    assert by_tick[3].poses["hamon"] == "work"
    assert by_tick[5].poses["hamon"] == "sleep"

def test_markers(story):
    m = {m.tick: m for m in story.moments}[2]
    assert m.markers["eustace"] == "talk" and m.markers["hamon"] == "work"

def test_the_thought_and_the_refusal(story):
    a = {m.tick: m for m in story.moments}[2].actions["hamon"]
    assert a.verb == "wiping the tables" and a.thought == "The tables are sticky."
    assert a.refused == "Wanted to talk to Gosha, but nobody by that name was around."
    assert {m.tick: m for m in story.moments}[3].actions["hamon"] == a      # carried with the pose

def test_go_to_reads_as_words(story):
    assert {m.tick: m for m in story.moments}[2].actions["eustace"].verb == "going to the bakery"

def test_recap_step_on_reflect(story):
    recaps = [s for s in story.steps if s.kind == "recap"]
    assert len(recaps) == 1 and story.moments[recaps[0].moment].tick == 5
    assert story.moments[recaps[0].moment].recap == [Change("eustace", "hamon", -2, -4, "He hides something.")]

def test_banners(story):
    by_tick = {m.tick: m for m in story.moments}
    assert by_tick[3].banners == ["The festival begins."]
    assert by_tick[5].banners == ["Nobody kept watch on the road."]

def test_actions_of_the_day_newest_first(story):
    assert [a.verb for a in story.actions_of("hamon", 3)] == ["wiping the tables"]

def test_an_unlisted_reason_reads_as_words():
    from story import refusal
    assert refusal("talk to Gosha", "brand_new_reason") == "Wanted to talk to Gosha, but brand new reason."
```

(`refusal(verb: str, reason: str) -> str` is the helper behind `Action.refused`.)

- [ ] **Step 3: Run, expect FAIL** — `ModuleNotFoundError: No module named 'story'`.
- [ ] **Step 4: Implement `story.py`** following the rules above.
- [ ] **Step 5: Run the whole suite, expect PASS.**
- [ ] **Step 6: Commit** — `git commit -m "Replay story: moments, one conversation at a time, poses, thoughts and end-of-day changes"`

---

### Task 3: Poses and the Idle sheet

**Files:**
- Create: `src/village/visual_replay/poses.py` (from `docs/superpowers/specs/assets/2026-12-11-poses-draft.py`)
- Modify: `Character.py`, `loop.py`, `game.py`, `replay.py` (pass the idle animations through)
- Test: `tests/test_replay_poses.py`

**Interfaces:**
- Produces: `poses.POSES: tuple[str, ...] = ("work", "craft", "rest", "think", "leisure", "sleep")`;
  `poses.frames(name: str, tint: tuple[int, int, int]) -> list[pygame.Surface]` — 4 frames, cached per
  (name, tint), each 48×48 at the walking sheet's pixel scale: the draft's 26×26 canvas is blitted at
  offset (11, 22), so the body sits where the sheet has it (bbox x 18..30, y 32..48).
  `loop.IDLE_SHEET = ROOT / "assets/Character/Idle/16x16 Idle-Sheet.png"`.
  `Character(name, role, walk_animations, pos, idle_animations=None)`; `Character.pose: str | None`
  (set by the replay); `Character.image` returns: pose frame if `pose` and not moving; else idle frame
  (row = `facing`) if not moving; else walking frame.

- [ ] **Step 1: Write the failing tests**

```python
def test_every_pose_has_four_frames_of_the_sheet_size():
    import poses
    for name in poses.POSES:
        frames = poses.frames(name, (130, 150, 205))
        assert len(frames) == 4 and all(f.get_size() == (48, 48) for f in frames)

def test_a_pose_keeps_the_feet_where_the_sprite_has_them():
    import poses
    standing = poses.frames("think", (255, 255, 255))[0].get_bounding_rect()
    assert standing.bottom == 48

def test_the_tint_colours_the_body_not_the_props():
    import poses
    blue = poses.frames("work", (130, 150, 205))[0]
    gold = poses.frames("work", (225, 185, 110))[0]
    assert blue.get_at((30, 43)) == gold.get_at((30, 43))      # anvil top (draft x 19, y 21)
    assert blue.get_at((22, 35)) != gold.get_at((22, 35))      # head (draft x 11, y 13)

def test_a_standing_villager_breathes(window):
    # Character with idle sheet, not moving, no pose: image changes between t=0 and t=0.3 s
    ...

def test_a_villager_with_a_pose_shows_it(window):
    ...  # character.pose = "sleep" → character.image is poses.frames("sleep", tint)[k]
```

(The two `...` tests: build a `Character` with `load_sheet(IDLE_SHEET)` for both sheets; compare
`image` surfaces with `pygame.image.tobytes`.)

- [ ] **Step 2: Run, expect FAIL** — `No module named 'poses'`.
- [ ] **Step 3: Implement** `poses.py` (move the draft's grids, `frame`, `sit`, `sleeping`; drop its
  preview code; place the 26×26 canvas so its bottom row is row 47 and the body columns match the sheet)
  and the `Character` changes. Load the Idle sheet in `App` and pass it to `GameScreen` → `Replay` →
  `Character`.
- [ ] **Step 4: Run the whole suite, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Villagers breathe when standing and show a pose for work, craft, rest, thought, leisure and sleep"`

---

### Task 4: Clock, Tips window, new HUD

**Files:**
- Create: `src/village/visual_replay/clock.py`, `tips.py`
- Modify: `replay.py` (`draw_hud` goes), `game.py`
- Test: `tests/test_replay_screens.py`

**Interfaces:**
- Produces: `clock.draw_clock(screen, topleft, tick: int, ticks_per_day: int, day: int, auto: bool, speed: int) -> pygame.Rect`
  — dial ~96 px: upper half window on a sky disc turning once a day (sun at noon on top, moon at
  midnight; sky colour dawn → day → dusk → night); below "14:00" (size 34 bold) and "Day 2" (22),
  and "▶ ×2" or "❚❚ ×1". `clock.sky_angle(tick, ticks_per_day) -> float` degrees, 0 at noon,
  180 at midnight. `tips.TipsWindow(size)` with `draw(screen)` and `handle(event) -> "close" | None`;
  rows: "Left / Right: step", "Space: auto play", "+ / -: speed", "S: skip conversation",
  "T: timeline", "Click a villager: sheet", "Click an icon: thought", "Escape: pause", "H: tips".
  `GameScreen.tips: TipsWindow | None`; H toggles; a "?" `ui.Button` at the top right opens it;
  a "H: tips" hint (size 18, muted) bottom left. Auto waits while tips are open.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("tick, angle", [(6, 0.0), (18, 180.0), (0, 270.0), (12, 90.0)])
def test_the_sun_is_on_top_at_noon(tick, angle):
    import clock
    assert clock.sky_angle(tick, 24) == pytest.approx(angle)

def test_h_and_question_mark_open_the_tips(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    press(app, pygame.K_h)
    assert app.view.tips is not None
    press(app, pygame.K_h)
    assert app.view.tips is None
    click(app, app.view.tips_button.rect.center)
    assert app.view.tips is not None
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**; `GameScreen` reads `ticks_per_day` from its `Story` (Task 6 wires
  `Story`; until then read it with `read_json(run.path / "config.json")`).
- [ ] **Step 4: Run the whole suite, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Replay HUD: a day-night clock, and the controls in a tips window"`

---

### Task 5: Icons and markers

**Files:**
- Create: `src/village/visual_replay/icons.py`
- Modify: `Character.py` (`draw_status` → `draw_marker`, `marker_rect`), `speech.py` (`TaskBubble` and `ICON_*` go)
- Test: `tests/test_replay_poses.py`

**Interfaces:**
- Produces: `icons.MARKERS = ("work", "craft", "rest", "think", "leisure", "sleep", "walk", "talk", "duty", "noticed", "overheard")`;
  `icons.icon(name) -> pygame.Surface` (16×16 source scaled ×2, cached). Cut from the icon block of
  `assets/Map/spr_tileset_sunnysideworld_16px.png` (around x 592–736, y 704–800): work (hammer),
  talk (speech bubble), duty ("!"), noticed ("?"). Drawn in code, same pixel style: think (cloud with
  dots), walk (footsteps), sleep ("Z"), leisure (note), rest (cup), craft (rolling pin), overheard (ear). `Character.marker: str | None`;
  `Character.marker_rect(camera) -> pygame.Rect | None` (above the name label, inside a small rounded
  frame); `Character.draw_marker(screen, camera)` (not while moving, except "walk" which follows).

- [ ] **Step 1: Write the failing tests**

```python
def test_every_marker_has_an_icon(window):
    import icons
    for name in icons.MARKERS:
        assert icons.icon(name).get_size() == (32, 32)

def test_the_marker_sits_above_the_head(window):
    ...  # marker_rect.bottom <= hitbox.top + 4 for a standing villager with a marker; None without
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**; pick the tileset tiles by looking at the sheet (`Read` the PNG), note
  their (x, y) in a dict at the top of `icons.py`.
- [ ] **Step 4: Run the whole suite, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Action markers: an icon above each busy villager"`

---

### Task 6: Replay driven by the story

**Files:**
- Modify: `replay.py` (rewrite on `Story`), `game.py`, `Character.py` (`say` for the "…" bubble)
- Delete: `dialogue.py` (the message log and the L key go)
- Test: `tests/test_replay_screens.py`

**Interfaces:**
- Consumes: `story.Story`, `Step`, `Moment`; `Character.pose`, `Character.marker`.
- Produces: `Replay(run_dir: Path, walk_animations, idle_animations)`; `replay.story`;
  `replay.idx`; `replay.step -> Step`; `replay.moment -> Moment`; `replay.line -> Line | None`;
  `replay.goto(idx, animate)`, `forward()`, `back()`, `skip()` (sets `idx` to
  `story.conversation_end(idx)` and `replay.summary` to that conversation's summary, or None);
  `replay.summary: str | None` (cleared by any other move); `replay.focus -> str | None` location of
  the current conversation; `update(dt, advance=True)`; `replay.clock` stays `(day, period, tick)`.
  `GameScreen` pans the camera towards `focus` (`camera.pan_to(world_point, dt)`, new, ~900 px/s)
  when the first line of a conversation comes up and its location is off screen.
- On a line step: speaker gets `Speech("…", kind, target, emotion)`, other bubbles cleared; poses,
  markers and targets come from `moment`.

- [ ] **Step 1: Write the failing tests**

```python
def test_back_and_forth_show_the_same_step(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0]); replay = app.view.replay
    seen = []
    for _ in range(len(replay.story.steps) - 1):
        seen.append(snapshot(replay)); press(app, pygame.K_RIGHT)
    for expected in reversed(seen):
        press(app, pygame.K_LEFT); assert snapshot(replay) == expected

def test_s_skips_to_the_end_of_the_conversation(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0]); replay = app.view.replay
    while replay.step.kind != "line":
        press(app, pygame.K_RIGHT)
    press(app, pygame.K_s)
    assert replay.idx == replay.story.conversation_end(replay.idx)
    assert replay.summary == "Eustace warned Berenice about the rain."
    press(app, pygame.K_RIGHT)
    assert replay.summary is None

def test_skip_without_summary_keeps_the_last_line(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0]); replay = app.view.replay
    goto_line(app, tick=2, conversation=1, line=0)     # Hamon's speech: no summary
    press(app, pygame.K_s)
    assert replay.summary is None and replay.line.text == "Fresh ale tonight!"

def test_s_does_nothing_outside_a_conversation(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0]); before = app.view.replay.idx
    press(app, pygame.K_s)
    assert app.view.replay.idx == before

def test_fast_auto_play_reaches_the_end(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    press(app, pygame.K_SPACE)
    for _ in range(4): press(app, pygame.K_PLUS)
    for _ in range(3000): frame(app, 0.05)
    assert app.view.replay.idx == len(app.view.replay.story.steps) - 1
```

Test helpers added to `tests/test_replay_screens.py` in this task, used by every later task:
`snapshot(replay)` = `(replay.idx, {n: (c.in_house, c.pose, c.marker, c.speech is not None) for n, c in replay.chars.items()})`;
`next_step(app)` presses Right until `replay.idx` changes (Task 7 makes Right complete the text first);
`goto_tick(app, tick)`, `goto_line(app, tick, conversation, line)`, `goto_kind(app, kind)` call
`next_step` until the step matches. The tests above use `next_step` where they say `press(app, pygame.K_RIGHT)`.
Update existing tests that used `replay.steps` or the log (`test_the_sheet_follows_the_moment_shown`,
`test_stepping_back_twice_in_one_frame`).

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Replay: one conversation at a time, Skip, and the camera goes to who is talking"`

---

### Task 7: Dialogue box

**Files:**
- Create: `src/village/visual_replay/dialogue_box.py`
- Modify: `game.py`, `replay.py` (auto hold starts when typing is done)
- Test: `tests/test_replay_screens.py`

**Interfaces:**
- Consumes: `replay.line`, `replay.summary`, `story.names`, `ui.job`, idle frame for the portrait.
- Produces: `DialogueBox(size)`; `box.show(line: Line | None, summary: str | None, turn: int, turns: int, speaker_role, names)`;
  `box.typed: int` characters shown; `box.done -> bool`; `box.update(dt)` (40 chars/s);
  `box.complete()`; `box.rect`; `box.skip_button: ui.Button`; `box.draw(screen)`.
  Head line: "Eustace Fletcher · Guard → Berenice Ravenscroft" / "→ everyone" / "whispers to …";
  emotion tag; "Overheard by Hamon Fairchild" when `overheard`; "2 / 6" and "Skip ▸▸" bottom right.
  With a summary: title "Summary", the summary text, no typing.
  Width `min(900, screen width - 40)`, bottom 20 px above the screen edge (above the timeline when shown).
  `GameScreen`: Right or a click on the box → `complete()` if not `done`, else `forward()`;
  click on Skip = S. Replay's auto hold counts down only once `box.done`.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_line_types_out_then_right_moves_on(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0]); replay = app.view.replay
    while replay.step.kind != "line": press(app, pygame.K_RIGHT)
    box = app.view.dialogue
    assert not box.done
    idx = replay.idx
    press(app, pygame.K_RIGHT); assert box.done and replay.idx == idx
    press(app, pygame.K_RIGHT); assert replay.idx == idx + 1

def test_the_whole_line_is_shown(window, tmp_path, runs):
    ...  # after complete(), box.typed == len(line.text) (never shortened)

def test_skip_button_shows_the_summary(window, tmp_path, runs):
    ...  # click box.skip_button.rect.center → replay.summary set, box shows it (box.text == summary)
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Replay dialogue box: portrait, whole line typed out, overheard by, skip"`

---

### Task 8: Thought card

**Files:**
- Create: `src/village/visual_replay/thought_card.py`
- Modify: `game.py`
- Test: `tests/test_replay_screens.py`

**Interfaces:**
- Consumes: `replay.moment.actions[npc]`, `Character.marker_rect`, `story.names`, `ui.job`.
- Produces: `ThoughtCard(action: Action, name, job, anchor: pygame.Rect, size)`; `card.rect`;
  `card.draw(screen)`. Layout: "Eustace · Guard — going to the bakery" (bold), the refused line if
  any (muted), the thought (italic, wrapped, at most 8 lines). Placed right of the villager, clamped
  to the screen. `GameScreen.card: ThoughtCard | None`; a click on a marker opens it (before the
  villager hit test); a click elsewhere or Escape closes it (Escape closes card, then sheet, then
  pauses); auto waits while open.

- [ ] **Step 1: Write the failing tests**

```python
def test_marker_click_opens_the_thought_not_the_sheet(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0]); view = app.view
    goto_tick(app, 2)                                  # helper: Right until replay.moment.tick == 2
    rect = view.replay.chars["hamon"].marker_rect(view.camera)
    click(app, rect.center)
    assert view.card is not None and view.sheet is None
    assert view.card.action.thought == "The tables are sticky."

def test_escape_closes_the_card_first(window, tmp_path, runs):
    ...  # card open → Escape → card None, pause None

def test_auto_play_waits_while_a_card_is_open(window, tmp_path, runs):
    ...  # same shape as test_auto_play_waits_while_a_sheet_is_open
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Click an action icon to read the thought behind it"`

---

### Task 9: "Today" tab in the sheet

**Files:**
- Modify: `character_sheet.py`, `game.py` (pass the story)
- Test: `tests/test_replay_screens.py`

**Interfaces:**
- Consumes: `story.actions_of(npc, tick)`.
- Produces: `CharacterSheet(history, story, npc, size, tick, tab="profile")`; tabs
  `"profile"`, `"memory"`, `"today"` (labels Profile / Memory / Today, three buttons across the
  sheet); `sheet.today: list[Action]`. Each entry: "08:00 · going to the bakery" (accent) then the
  thought (wrapped, max 3 lines). Empty: "Nothing done yet today.".

- [ ] **Step 1: Write the failing test**

```python
def test_today_tab_lists_the_day_actions(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0])
    goto_tick(app, 3); click_villager(app, "hamon")
    click(app, app.view.sheet.tabs["today"].rect.center)
    assert app.view.sheet.tab == "today"
    assert [a.verb for a in app.view.sheet.today] == ["wiping the tables"]
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Villager sheet: what they did today and why"`

---

### Task 10: Facing and strolling

**Files:**
- Modify: `Character.py`, `replay.py`
- Test: `tests/test_replay_poses.py`

**Interfaces:**
- Produces: `Character.face(other: Character)` (sets `facing` with `direction_to_row`);
  `Character.stroll: bool` (set by the replay each step); `Character.update(dt)` while `stroll` and
  inside: every 3–8 s (random) walks at speed 40 to a free spot of the same location among
  `CHARACTER_HOUSE_POSITIONS[role][location]` for all roles (a spot is free if no other villager
  stands within 12 px of it). `teleport()` and any step change put it back on its own spot and stop
  the stroll. `Replay`: speaker and target face each other on a line step; `stroll = True` only for a
  villager with no pose, no marker other than "walk", and in no conversation of the moment.

- [ ] **Step 1: Write the failing tests**

```python
def test_only_idle_villagers_stroll(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0]); goto_tick(app, 2)
    chars = app.view.replay.chars
    assert not chars["eustace"].stroll        # talking
    assert not chars["hamon"].stroll          # working
    goto_tick(app, 7)
    assert chars["berenice"].stroll           # nothing to do at tick 7

def test_a_strolling_villager_stays_in_their_building(window):
    ...  # stroll for 60 simulated seconds: in_house unchanged, pos always one of the spots or between two

def test_speaker_and_listener_face_each_other(window, tmp_path, runs):
    ...  # on the first line step at tick 2, eustace faces right/left towards berenice and berenice the opposite
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Villagers face whom they talk to and stroll when they have nothing to do"`

---

### Task 11: Ear, banners, intro and end-of-day cards

**Files:**
- Create: `src/village/visual_replay/cards.py`
- Modify: `replay.py`, `game.py`
- Test: `tests/test_replay_screens.py`

**Interfaces:**
- Produces: `cards.Banner(texts: list[str], size)` drawn top centre under the clock row, one line
  each, for the whole `tick` step and until the next tick; `cards.IntroCard(facts, size)` on the first
  step when `story.facts` is not empty; `cards.RecapCard(changes: list[Change], names, size)` on a
  `recap` step: title "The day is over", grouped by villager, "Eustace → Hamon" then hearts old → new
  (`ui.hearts`, `ui.draw_heart`), then the note (max 2 lines). Auto hold on a recap step:
  `reading_time(" ".join(c.note for c in changes))`. Ear: on a line step, every villager in
  `line.overheard` gets marker "overheard".

- [ ] **Step 1: Write the failing tests**

```python
def test_overhearing_villagers_get_an_ear(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0]); goto_line(app, tick=2, conversation=0, line=0)
    assert app.view.replay.chars["hamon"].marker == "overheard"

def test_end_of_day_card_on_the_recap_step(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0]); goto_kind(app, "recap")
    assert app.view.recap_card is not None
    assert app.view.recap_card.changes[0].note == "He hides something."

def test_banner_on_announcement(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0]); goto_tick(app, 3)
    assert app.view.banner.texts == ["The festival begins."]
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Replay: ear for overhearing, banners, intro card and end-of-day changes"`

---

### Task 12: Timeline (T) and lit windows

**Files:**
- Create: `src/village/visual_replay/timeline.py`
- Modify: `game.py`, `replay.py` (`draw_filter` adds the glow)
- Test: `tests/test_replay_screens.py`

**Interfaces:**
- Produces: `Timeline(story, size)`; `timeline.visible: bool` (T toggles, default False);
  `timeline.rect` (full width minus 40, 36 px high, 20 px from the bottom; the dialogue box moves up
  by its height when visible); `timeline.tick_at(x) -> int`; `timeline.handle_click(pos) -> int | None`
  step index (`story.first_step` of the latest moment with tick ≤ clicked tick). Day separators,
  hour notches every 6 h, dots: white conversation, gold banner, pink recap; a cursor on the current
  tick. Lit windows: at `period` evening and night, a warm glow (alpha circle, radius ~40 px) drawn
  after the tint at each `HOUSE_EXITS` point shifted 30 px up, only for buildings with someone inside.

- [ ] **Step 1: Write the failing tests**

```python
def test_t_shows_the_timeline_and_a_click_jumps(window, tmp_path, runs):
    app = start(window, tmp_path, runs[0]); view = app.view
    press(app, pygame.K_t); assert view.timeline.visible
    x = view.timeline.rect.right - 2
    click(app, (x, view.timeline.rect.centery))
    assert view.replay.step.moment == len(view.replay.story.moments) - 1

def test_the_timeline_is_hidden_by_default(window, tmp_path, runs):
    assert not start(window, tmp_path, runs[0]).view.timeline.visible
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole suite, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Replay timeline on T, and lit windows at night"`

---

### Task 13: Every local run plays, README

**Files:**
- Create: `scripts/replay_smoke.py`
- Modify: `README.md` (Scripts section)

**Interfaces:**
- Produces: `python scripts/replay_smoke.py` — headless; for each run of `docs/weekend/eval/`: open it
  with `App`, open the Tips, step to the end pressing S on every line step, open the sheet (all tabs)
  and a thought card for each villager on every 10th step, then step back to the start; prints
  `runs N, steps M, problems K` and each problem with the run name; exit code 1 if K > 0.

- [ ] **Step 1: Write the script.**
- [ ] **Step 2: Run it** — `SDL_VIDEODRIVER=dummy .venv/bin/python scripts/replay_smoke.py` — expected
  last line `runs 36, steps …, problems 0`. Fix every problem in the module at fault (with a test in
  that module's test file reproducing it first).
- [ ] **Step 3: README** — replace the replay hint with: "Graphic replay (pip install -e ".[viz]"):
  pick a run in the window, or name one. H: tips. Click a villager for their sheet, an icon for their
  thought. S skips a conversation, T shows the timeline, Escape pauses."
- [ ] **Step 4: Run the whole suite, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Replay smoke test over every local run; README"`

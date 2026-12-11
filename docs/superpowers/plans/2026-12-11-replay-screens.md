# Replay Screens Implementation Plan

**Goal:** Run list, pause menu and character sheet in the graphic replay.

**Architecture:** Two data modules without Pygame read a run folder; three screen modules
draw them; `loop.py` switches between the run list and the game.

**Tech Stack:** Python 3.12, pygame, pytmx, pytest with `SDL_VIDEODRIVER=dummy`.

**Spec:** `docs/superpowers/specs/2026-12-11-replay-screens-design.md`

## Global Constraints

- On-screen text in French; code, comments, docs and commits in English.
- A missing or broken file in a run folder never closes the window.
- Modules of `visual_replay/` import each other by bare name, as they do today.

## Review Focus

- A run still in progress (no `summary.json`): listed as unfinished, and opens.
- An empty or corrupt `events.jsonl`: a message in the run list, no crash.
- No runs at all: the list says so; Enter and arrows do nothing.
- A villager with no memory yet: the Memory tab says so.
- Long texts (situation, memories): wrapped and cut inside their panel.

## Tasks

### Task 1: What a villager is, thinks and remembers at a tick

**Files:** create `npc_data.py`; test `tests/test_replay_data.py`.

**Produces:** `RunHistory(run_dir)` with `profile(npc) -> Profile(name, age, role)`,
`relations(npc, tick) -> list[tuple[str, int]]` (name, affinity, best first),
`memories(npc, tick, count=5) -> list[MemoryEntry]`.

Start from `snapshots/start.json`, apply `memory_added`, `memory_refreshed` and `reflect`
events up to the tick, rank with `village.agents.retrieval.retrieve` without relevance.

### Task 2: What runs there are

**Files:** create `run_data.py`; test `tests/test_replay_data.py`.

**Produces:** `read_run(folder) -> RunInfo`, `find_runs(roots) -> list[RunInfo]`
(newest first). `RunInfo`: `path, scenario, model, date, situation, days, villagers,
seed, status, ticks_run, calls`.

### Task 3: Screens

**Files:** create `ui.py`, `run_menu.py`, `game.py`, `pause_menu.py`,
`character_sheet.py`; rewrite `loop.py`; modify `replay.py` (`update(dt, advance=True)`,
hint line), `Character.py` (`hitbox(camera)`, `teleport` clears `moving`); tests
`tests/test_replay_screens.py`, `tests/test_visual_replay.py`.

**Consumes:** `RunHistory`, `RunInfo`.

**Produces:** `loop.App(screen, roots, run=None)` with `handle(event)`, `update(dt)`,
`draw()`, `running`, and `view` (a `RunMenu` or a `GameScreen`).

# Graphic replay: game feel (dialogue, actions, clock, life in the village)

## Why

The graphic replay (`src/village/visual_replay/`) shows a finished run, but it does not make you want
to read it. Lines from two or three conversations pile up in big boxes at the bottom of the screen,
actions show as plain words ("Work", "Rest", "Think") because `assets/icons/` does not exist, the HUD
is a French status line with the controls written out, villagers stand frozen on one walking frame, and
there is no way to learn *why* a villager did something, although every decision carries its thought.

The goal: watching a run should feel like a small game. One conversation at a time in a proper
dialogue box, actions you can see, a clock you read at a glance, villagers that look alive, and the
reasoning behind every action one click away.

## Goals

1. All on-screen text in English (HUD, menus, sheet, jobs, memory kinds, notes).
2. Conversations play one at a time in a dialogue box; a Skip control jumps to the end of the
   current conversation and shows its summary.
3. Actions are shown with animated poses drawn for the villager sprite, the same set for every job.
4. A clock in the top-left corner: a sky dial (sun by day, moon by night) above the hour and day.
   Controls move to a Tips window (H key or a "?" button).
5. Standing villagers breathe (Idle sheet), face whom they talk with, and stroll inside their building
   when they have nothing to do.
6. Clicking the action marker above a villager shows the thought behind the action (and why an action
   failed, when it did). The sheet gets a "Today" tab listing the day's actions and thoughts.
7. Small extras: an end-of-day card with the opinion changes,
   a banner for announcements and neglected duties, a timeline shown with T.

## Non-goals

- Changing the engine, the prompts or the run files. The replay only reads what runs already record.
- Job-specific poses. Villagers work little and always indoors: one work pose for everyone.
- Sound, music, saving the player's position in a run.
- New sprite artwork from outside the repo. Poses are drawn in code (see Approaches).

## Anti-goals

- Anything that breaks stepping back: the state on screen must still depend only on the step number.
- Hiding information that is there today: examination findings, neglected duties and the starting
  facts must still reach the player.
- A villager walking while someone talks to them or while they work or sleep.

## What the runs contain (checked on the pilot runs)

- `ticks_per_day` is 24 in every pilot run (`config.json` → `scenario.settings.ticks_per_day`);
  tick 0 is 06:00, so `hour = (6 + tick % tpd * 24 // tpd) % 24` (same formula as
  `village.world.clock.Clock.hour`). Use 24 when the setting is missing.
- `action` events: every one has `payload.thought`; `outcome` is `executed`, `interrupted`, `conflict`
  or `illegal`; `reason` explains a non-executed outcome (`invited`, `taken_along`,
  `drawn_into_conversation`, ...); `executed` (may be null) and `requested` give the action type,
  target, location and task. `actors[0]` is the villager who decided.
- `utterance`: `conversation_id`, `turn`, `emotion`, `whisper`, `overheard_by`, `noticed_by`.
- `conversation_ended`: `summary`, one or two sentences written by the engine.
- `reflect`: `opinion_changes` = `[{npc, old, new, note}]`, at tick 18 of each day (midnight).
- `announced`: `payload.news`, for all villagers. `duty_neglected`: `payload.text`.
- Two thirds of the ticks with conversations have two or three at once.
- A villager has nothing to do in about 1 % of the ticks (talking 36 %, working 25 %, sleeping 22 %,
  walking 16 %).

## Approaches

**Conversations.** (A) One conversation at a time: the camera goes to the group, a dialogue box at
the bottom shows the line, Skip moves to the next conversation. (B) Keep all conversations of a tick
in parallel, bubbles on the map and a foldable chat panel with one tab per conversation.
**Chosen: A** (the user's pick): more readable and feels like a game; it changes how steps are built.

**Poses.** (A) Draw them in code, pixel by pixel, from the existing 12×16 villager. (B) Download the
Sunnyside World pack the map comes from (actions still in development, different character style).
**Chosen: A** (the user's pick), after a preview of six poses was approved.

## The design

### Steps

A step stays the unit of navigation, and the screen is still rebuilt from the step number alone.
Steps of one tick, in order:

1. `tick` step: villagers move to where they are this tick, poses and markers appear, notes of the
   tick show as banners (examinations, neglected duties, announcements). The first `tick` step of the
   run also shows the starting facts in an intro card.
2. For each conversation of the tick, in the order it started: one `line` step per utterance.
3. `recap` step, only on a tick with `reflect` events: the end-of-day card.

Utterances without a conversation (speeches to the whole room) are a conversation of their own.

Skip (S key or the Skip button in the dialogue box) goes to the last `line` step of the current
conversation and shows the conversation's summary in the box instead of the line, until the next
step. The summary is a passing overlay, not part of the step state: coming back to that step later
shows the line (my call). Skip does nothing on `tick` and `recap` steps; a conversation without a
summary (old runs) shows its last line. Right / Left still move one step. In auto mode the hold time of a `line` step stays
`reading_time(text)`; a `recap` step holds by its total text length.

When a conversation's first line comes up, the camera pans smoothly to its location if the location
is off screen. The player can still drag the camera at any time.

### Dialogue box

Replaces the bottom message log (and the L key). Bottom centre, about 900 px wide (never wider than
the screen minus 40), shown only on `line` steps:

- left: the speaker's portrait (Idle frame, tinted, scaled ×4);
- head line: name, job, then "to Berenice" / "to everyone" / "whispers to Berenice";
- the text, typed out at about 40 characters per second; a click on the box or Right first
  completes the text, the next press moves on; the whole text, never shortened. In auto mode the
  hold time starts once the text is complete (my call);
- emotion shown as a small coloured tag (colours of `EMOTION_BORDER`);
- "Overheard by Hamon, Gosha" under the text when `overheard_by` is not empty;
- bottom right: "2 / 6" turn counter and a "Skip ▸▸" button.

On the map, during a line only the speaker gets a small "…" bubble bordered with the emotion colour;
the other speech bubbles go away.

### Poses and markers

A new module draws the pose frames in code, built from the approved draft
`docs/superpowers/specs/assets/2026-12-11-poses-draft.py` (preview next to it,
`2026-12-11-poses-preview.png`; the draft's own frame size and layers can be kept): `work` (hammer on an anvil), `craft`
(kneading at a table), `rest` (sitting on a stool), `think` (hand on chin, dots then a bubble),
`leisure` (hop with a music note), `sleep` (head on a pillow under a blanket, rising Z). 4 frames
each, front view. Body pixels use the sprite palette and get the role tint; props keep their colours.

Mapping: task kind `work` → work, `craft` → craft, `rest` → rest, `leisure` → leisure,
`expression` → think, examined → think, sleeping → sleep.

A marker is a small icon above the head of every villager with a visible action this step:
pose actions, walking (`go_to`), talking, neglected duty (!), noticed a whisper (?). Overhearing is told only in the dialogue box.
Icons are cut from the tileset's icon block where one fits (hammer, speech bubble, magnifier, !, ?)
and drawn in code otherwise (footsteps, Z, note), in the same pixel style. The marker replaces
the current status bubbles.

### Thought card

Clicking a marker opens a small card next to the villager (clicking the body still opens the sheet):

- "Eustace · Guard — going to the bakery" (the action in words, from `executed` or `requested`);
- the thought, in italics;
- for an action not executed: "Wanted to <requested>, but <reason in words>", for instance
  "was taken along by Gosha" for `taken_along`;
- when a villager has several actions in one tick (a refused one, then another), the card shows
  the last one, with the "Wanted to" line of the refused one above it (my call);
- for a task lasting several ticks: the thought of the action that started it;
- sleep without an action: "Asleep for the night."

Auto mode waits while the card is open, as it does for the sheet. Escape or a click elsewhere closes it.

The character sheet gets a third tab, "Today": the day's actions up to the current tick, newest first,
each with its hour, the action in words and the thought.

### Clock, tips, timeline

Top-left: a round dial whose upper half is a window on the sky; a disc behind it turns once a day
with the sun on one side and the moon on the other, sky colour going from dawn to day to dusk to
night. Under the dial: "14:00" large, "Day 2" small, and a play / pause sign with the speed ("▶ ×2").
Our own drawing, inspired by the idea of a day-night dial; no copied artwork.

The step counter and the written controls leave the HUD. H or a "?" button (top right) opens a Tips
window listing the controls. A small "H: tips" stays in a corner.

T shows or hides a timeline at the bottom of the screen (above the dialogue box): days separated,
hours marked, dots for conversations, announcements and end-of-day cards; a click jumps to the first
step of that tick.

### Life in the village

- Standing villagers use the Idle sheet (it is loaded nowhere today) instead of the first walking frame.
- In a conversation being played, the speaker and the listener face each other.
- Strolling: a villager with no pose and no conversation this tick (arrived after a walk, or free)
  walks slowly between free spots of their building, pausing a few seconds at each. The spots are the
  ones `CHARACTER_HOUSE_POSITIONS` already defines for that location, all roles together. Strolling
  is decoration: it is not part of the step state, and changing step puts villagers back on their spot.

### Extras

- End-of-day card (`recap` step): one line per opinion change: "Eustace → Gosha ♥♥♡ → ♥♡♡" and the
  note, grouped by villager. Hearts as in the sheet.
- Banner at the top centre for an announcement, a neglected duty, an examination finding: shown on the
  `tick` step of its tick.
- Lit windows at night: optional, last.

### English

Every string the player sees: HUD, run list ("seed", "finished" / "unfinished", hints, empty list,
"No context recorded."), pause menu (Resume, Run info, Run list, Quit, model, scenario, duration,
status, model calls with English task names, started, folder), sheet (Profile, Memory, Today, memory
kinds), jobs (Guard, Farmer, Tavern keeper, Baker, Apprentice, Villager), notes. Comments in the
package also move to English when the file is touched.

## Constraints

- Pygame + pytmx, no new dependency.
- Tests run headless (`SDL_VIDEODRIVER=dummy`), TDD, `pytest -q` green.
- Target: the 36 runs of `docs/weekend/eval/` (the ones to present) must open and play to the end
  without an error. Older runs in `runs/` are not a target. In the weekend runs, 7 % of the
  conversations (1 or 2 turns, ended by the speaker) have no summary: Skip then shows the last line.
- Viewer only: CLAUDE.md's "regenerate the overview" step does not apply.

## Left to the builder

- Exact sizes, colours and fonts, within the pixel style of the map.
- Which tileset tiles serve as icons.
- Typing speed and camera pan speed, if the values above feel wrong in play.
- Code layout inside `src/village/visual_replay/` (likely new modules: poses, dialogue box, clock,
  thought card, timeline).

## Build order

1. English, clock and Tips, Idle sheet, poses and markers.
2. Steps one conversation at a time, dialogue box, Skip with summary, thought card, "Today" tab.
3. Facing and strolling, end-of-day card, banners, timeline, lit windows.

## Changes after the first build

Asked for after playing the weekend runs:

- Villagers stand where the tick leaves them. The engine moves a villager during the tick, before
  its conversations, so a moment takes its positions from the next tick's start (on the last tick,
  from the tick's own `go_to` moves). Before, 29 % of the overhearers of one run were drawn in
  another building, and a walk played under the next tick's thought.
- A `go_to` aimed at a person reads "going to the bakery to find Bertram Hawthorne", and refused
  "go and find Bertram Hawthorne": the model often believes the person is somewhere else, and the
  engine takes the villager to where they really are.
- No ear icon: "Overheard by …" in the dialogue box is enough.
- After Skip, the box's button reads "Continue >>" and moves on.
- The end-of-day card has a "Skip the evening >>" button; S does the same.
- While auto play is paused, villagers stop strolling and breathing; a walk the player started
  with Right still ends.

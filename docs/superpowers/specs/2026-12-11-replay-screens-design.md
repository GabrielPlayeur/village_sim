# Graphic replay: run list, pause menu, character sheet

## Why

The replay opens one run given on the command line. To explore runs, the user wants to
pick one inside the window, leave it for another, see which model made it, and look into
a villager's head while watching.

## Approach

Stay in Pygame, inside `src/village/visual_replay/`. A web interface was the other way;
it would mean rewriting the replay.

## Screens

1. **Run list**, shown at launch (a run given on the command line opens directly).
   Lists the runs of `runs/` and `docs/weekend/eval/`, newest first: scenario, model,
   date. Beside the list, the context of the selected run: its situation, villagers,
   number of days. A button starts it.
2. **Pause menu** (Escape): resume, run information (model, scenario, length, model
   calls), back to the run list, quit.
3. **Character sheet** (click on a villager), with two tabs:
   - *Profile*: name, job, age, and each relation as hearts: red for a positive affinity,
     broken for a negative one, from -5 to +5.
   - *Memory*: the 5 memories that count most at the moment shown, by importance and
     freshness.
   Relations and memories follow the moment on screen, also when going back.

## Also

Fix the crash when stepping back twice within one frame.

## Constraints

- On-screen text in French, like the existing replay; code and docs in English.
- A missing or broken file in a run folder never closes the window.

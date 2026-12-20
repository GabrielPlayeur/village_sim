"""A tiny run folder, as the engine writes them, for the tests of the graphic replay."""

import json
from pathlib import Path

PEOPLE = {
    "eustace": ("Eustace Fletcher", 43, "guard", "guard_post"),
    "berenice": ("Berenice Ravenscroft", 31, "baker", "bakery"),
    "hamon": ("Hamon Fairchild", 55, "tavern_keeper", "tavern"),
}


def memory(id, tick, kind, content, importance):
    return dict(
        id=id,
        tick=tick,
        kind=kind,
        content=content,
        source="eustace",
        importance=importance,
    )


def tick_started(tick, **moved):
    positions = {npc: home for npc, (_, _, _, home) in PEOPLE.items()} | moved
    payload = {"day": 1, "time_of_day": "morning", "positions": positions}
    return tick, "tick_started", list(PEOPLE), payload


def remembers(tick, entry, kind="memory_added"):
    return tick, kind, ["eustace"], {"memory": entry}


LOCATIONS = {
    "bakery": "the bakery",
    "tavern": "the Copper Kettle tavern",
    "guard_post": "the guard post",
}


def say(tick, speaker, target, text, conversation, emotion="neutral", overheard=()):
    """One utterance; a target of None is a speech to the whole room."""
    payload = {
        "text": text,
        "emotion": emotion,
        "whisper": False,
        "location": PEOPLE[speaker][3] if target is None else "bakery",
        "overheard_by": list(overheard),
        "noticed_by": [],
        "conversation_id": conversation,
    }
    actors = [speaker] + ([target] if target else [])
    return tick, "utterance", actors, payload


def action(tick, npc, thought, requested, executed=True, outcome="executed", reason=None):
    move = {"type": None, "target": None, "location": None, "task": None, "task_kind": None}
    requested = {**move, **requested}
    payload = {
        "requested": requested,
        "executed": requested if executed else None,
        "outcome": outcome,
        "reason": reason,
        "thought": thought,
    }
    return tick, "action", [npc], payload


def activity(tick, kind, npc, type, task_kind=None, duration=1, task=None):
    act = {"type": type, "task": task, "task_kind": task_kind, "duration": duration}
    return tick, kind, [npc], {"activity": act}


def events():
    """At tick 2 Eustace walks to the bakery and talks with Berenice, while Hamon
    wipes the tables; at tick 3 the festival is announced; at tick 5 Eustace hears
    about the coin and thinks less of Hamon, who goes to sleep; at tick 7 Eustace
    walks to the tavern."""
    npcs = {n: {"role": role, "home": home} for n, (_, _, role, home) in PEOPLE.items()}
    oath = memory("m1", 0, "background", "I swore to keep the peace.", 8)
    bread = memory("m2", 0, "observation", "Berenice is baking.", 2)
    coin = memory("m3", 5, "heard", "The common coin is gone.", 8)
    sour = {"npc": "hamon", "old": -2, "new": -4, "note": "He hides something."}
    warm = {"npc": "eustace", "old": 1, "new": 2, "note": "He warned me about the rain."}
    summary = "Eustace warned Berenice about the rain."
    return [
        (0, "run_started", list(PEOPLE), {"npcs": npcs, "locations": LOCATIONS}),
        (0, "fact_given", ["eustace"], {"text": "The common coin is kept at the tavern."}),
        tick_started(0),
        remembers(0, oath),
        remembers(0, bread),
        tick_started(2),  # Eustace goes to the bakery during tick 2
        action(2, "eustace", "I must warn Berenice.", {"type": "go_to", "location": "bakery"}),
        say(2, "eustace", "berenice", "Look at that sky.", "c1", "curious", ["hamon"]),
        say(2, "berenice", "eustace", "Rain would spoil the bread.", "c1"),
        (2, "conversation_ended", ["eustace", "berenice"], {"conversation_id": "c1", "summary": summary}),
        say(2, "hamon", None, "Fresh ale tonight!", None),
        action(
            2, "hamon", "Gosha owes me.", {"type": "talk_to", "target": "gosha"},
            executed=False, outcome="illegal", reason="unknown_target",
        ),
        action(
            2, "hamon", "The tables are sticky.",
            {"type": "do_task", "task": "wiping the tables", "task_kind": "work"},
        ),
        activity(2, "activity_started", "hamon", "task", "work", 3, "wiping the tables"),
        tick_started(3, eustace="bakery"),
        (3, "announced", ["hamon"], {"news": "The festival begins."}),
        tick_started(5),
        remembers(5, coin),
        (5, "reflect", ["eustace"], {"opinion_changes": [sour]}),
        (5, "reflect", ["berenice"], {"opinion_changes": [warm]}),
        activity(5, "activity_ended", "hamon", "task", "work", 3, "wiping the tables"),
        activity(5, "activity_started", "hamon", "sleep", duration=6),
        (5, "sleep_started", ["hamon"], {}),
        (5, "duty_neglected", ["eustace"], {"text": "Nobody kept watch on the road."}),
        tick_started(7),  # the engine moves a villager during the tick, as here
        action(7, "eustace", "Time for an ale.", {"type": "go_to", "location": "tavern"}),
        remembers(7, {**bread, "tick": 7}, kind="memory_refreshed"),
    ]


def make_run(folder: Path, *, config=True, summary=True, start=True) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "events.jsonl", "w", encoding="utf-8") as f:
        for seq, (tick, kind, actors, payload) in enumerate(events()):
            line = dict(seq=seq, tick=tick, type=kind, actors=actors, payload=payload)
            f.write(json.dumps(line) + "\n")
    if config:
        characters = [
            {"id": n, "name": name, "age": age, "role": role}
            for n, (name, age, role, _) in PEOPLE.items()
        ]
        characters[0] |= {
            "backstory": "A soldier's son who swore to keep the peace.",
            "routine": "Walks the road at dawn and drinks at the tavern at night.",
            "goals": ["Find the thief.", "Earn a captain's rank."],
            "secret": "He once took a bribe.",
        }
        scenario = {
            "name": "festival_2",
            "situation": "The festival begins on day 3.",
            "days": 4,
            "seed": 2,
            "settings": {},
        }
        _write(folder / "config.json", characters=characters, scenario=scenario)
        task = {"model": "deepseek/deepseek-v4.1-flash"}
        _write(folder / "run.json", tasks={"decide": task, "speak": task})
    if summary:
        _write(
            folder / "summary.json",
            status="finished",
            ticks_run=96,
            llm_calls={"decide": 5, "speak": 7},
        )
    if start:
        opinions = {"berenice": {"affinity": 3}, "hamon": {"affinity": -2}}
        npcs = {"eustace": {"opinions": opinions, "memories": []}}
        (folder / "snapshots").mkdir(exist_ok=True)
        _write(folder / "snapshots" / "start.json", npcs=npcs)
    return folder


def _write(path: Path, **content):
    path.write_text(json.dumps(content), encoding="utf-8")

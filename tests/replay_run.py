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


def events():
    """At tick 5 Eustace hears about the coin and thinks less of Hamon; at tick 7 he
    walks to the tavern."""
    npcs = {n: {"role": role, "home": home} for n, (_, _, role, home) in PEOPLE.items()}
    oath = memory("m1", 0, "background", "I swore to keep the peace.", 8)
    bread = memory("m2", 0, "observation", "Berenice is baking.", 2)
    coin = memory("m3", 5, "heard", "The common coin is gone.", 8)
    sour = {"npc": "hamon", "old": -2, "new": -4, "note": "He hides something."}
    return [
        (0, "run_started", list(PEOPLE), {"npcs": npcs}),
        tick_started(0),
        remembers(0, oath),
        remembers(0, bread),
        tick_started(5),
        remembers(5, coin),
        (5, "reflect", ["eustace"], {"opinion_changes": [sour]}),
        (5, "sleep_started", ["hamon"], {}),
        tick_started(7, eustace="tavern"),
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

"""What each NPC does with its time, to be compared with its card."""

from collections import Counter, defaultdict
from math import log2
from statistics import mean
from typing import Any

from village.models.records import Event
from village.recording.common import of_type, ratio, waking_positions, waking_ticks


def task_metrics(events: list[Event]) -> dict[str, Any]:
    """Diversity of tasks, and time spent at work.

    Entropies are in bits, over the kinds of the tasks started. The rests imposed by the
    engine are not tasks anybody chose, so they do not count.
    """
    npcs = next(of_type(events, "run_started")).actors
    texts: dict[str, set[str]] = {npc: set() for npc in npcs}
    kinds: dict[str, Counter[str]] = {npc: Counter() for npc in npcs}
    for event in of_type(events, "activity_started"):
        activity, npc = event.payload["activity"], event.actors[0]
        if activity["type"] == "task" and activity["is_chosen"]:
            texts[npc].add(activity["task"].strip().lower())
            kinds[npc][activity["task_kind"]] += 1
    total: Counter[str] = sum(kinds.values(), Counter())
    worked = _ticks_at_work(events)
    waking = len(waking_ticks(events))
    return {
        "started": sum(total.values()),
        "by_kind": dict(total),
        "kind_entropy": entropy(total),
        "work_share": ratio(sum(worked.values()), waking * len(npcs)),
        "mean_distinct_per_npc": round(mean(len(t) for t in texts.values()), 2),
        "per_npc": {
            npc: {
                "distinct": len(texts[npc]),
                "kind_entropy": entropy(kinds[npc]),
                "work_share": ratio(worked[npc], waking),
            }
            for npc in npcs
        },
    }


def entropy(counts: Counter[str]) -> float | None:
    """Shannon entropy in bits: 0 when everything is the same, None when empty."""
    total = sum(counts.values())
    if not total:
        return None
    shares = [count / total for count in counts.values() if count]
    return round(sum(-share * log2(share) for share in shares), 3)


def npc_metrics(events: list[Event]) -> dict[str, Any]:
    """Behaviour of each NPC next to its card, for correlations across runs."""
    start = next(of_type(events, "run_started")).payload
    center = start["center"]
    positions = waking_positions(events)
    initiated = Counter(e.actors[0] for e in of_type(events, "conversation_started"))
    said = Counter(e.actors[0] for e in of_type(events, "utterance"))
    whispered = Counter(
        e.actors[0] for e in of_type(events, "utterance") if e.payload["whisper"]
    )
    result = {}
    for npc, card in start["npcs"].items():
        here = [tick for tick, where in positions.items() if where[npc] == center]
        # Every path crosses the center, so a single tick there may just be a passage.
        stays = [t for t in here if t - 1 in here or t + 1 in here]
        result[npc] = {
            **card,
            "conversations_initiated": initiated[npc],
            "lines_said": said[npc],
            "whisper_rate": ratio(whispered[npc], said[npc]),
            "center_share": ratio(len(here), len(positions)),
            "center_share_without_passages": ratio(len(stays), len(positions)),
        }
    return result


def whisper_metrics(events: list[Event]) -> dict[str, Any]:
    """How often NPCs whisper, about what, and whether people notice."""
    lines = [event.payload for event in of_type(events, "utterance")]
    whispers = [line for line in lines if line["whisper"]]
    noticed = [len(line["noticed_by"]) for line in whispers]
    return {
        "count": len(whispers),
        "share_of_lines": ratio(len(whispers), len(lines)),
        "rumor_share": ratio(
            sum(line["mentions_rumor"] is not None for line in whispers), len(whispers)
        ),
        "mean_observers": ratio(sum(noticed), len(whispers)),
        "unnoticed": noticed.count(0),
    }


def _ticks_at_work(events: list[Event]) -> Counter[str]:
    """Waking ticks each NPC spent on tasks of kind "work"."""
    waking = set(waking_ticks(events))
    worked: Counter[str] = Counter()
    current: dict[str, str | None] = defaultdict(lambda: None)
    tick = 0
    for event in events:
        if event.tick != tick:
            # Nothing more can change during this tick.
            if tick in waking:
                worked.update(npc for npc, kind in current.items() if kind == "work")
            tick = event.tick
        if event.type == "activity_started":
            current[event.actors[0]] = event.payload["activity"]["task_kind"]
        elif event.type == "activity_ended":
            current[event.actors[0]] = None
    if tick in waking:
        worked.update(npc for npc, kind in current.items() if kind == "work")
    return worked

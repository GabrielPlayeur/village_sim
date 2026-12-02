"""Intentions, plans, opinions and facts, computed only from the events of a run."""

from collections import defaultdict
from typing import Any

from village.models.records import Event
from village.recording.common import (
    count_origins,
    of_type,
    ratio,
    waking_positions,
    waking_ticks,
)

TOP_PAIRS = 5


def intention_metrics(events: list[Event]) -> dict[str, Any]:
    """Intentions formed, their origin, and how many led to an action."""
    last_waking = max(waking_ticks(events), default=-1)
    latest: dict[str, dict[str, Any]] = {}  # last known state of each intention
    formed_at: dict[str, int] = {}
    duplicates = 0
    for event in events:
        if event.type != "reflect":
            continue
        current = event.payload["intentions"]
        texts = [intention["text"] for intention in current]
        duplicates += len(texts) - len(set(texts))
        for intention in current:
            latest[intention["id"]] = intention
            formed_at.setdefault(intention["id"], event.tick)
    acted = {
        e.payload["intention_id"]
        for e in of_type(events, "action")
        if e.payload["outcome"] == "executed"
        and e.payload["executed"]["type"] != "continue"
    }
    # Nothing can be done about an intention formed during the last night.
    had_a_chance = [i for i, tick in formed_at.items() if tick <= last_waking]
    by_origin = count_origins(list(latest.values()))
    return {
        "formed": len(latest),
        "by_origin": by_origin,
        "seeded_share": ratio(by_origin["seeded"], len(latest)),
        "acted_on_share": ratio(len(acted & set(had_a_chance)), len(had_a_chance)),
        "exact_duplicates": duplicates,
    }


def plan_metrics(events: list[Event]) -> dict[str, Any]:
    """A slot is followed if the NPC is there for at least half of its ticks."""
    positions = waking_positions(events)
    followed = total = 0
    for event in of_type(events, "reflect"):
        npc = event.actors[0]
        for slot in event.payload["plan"]:
            ticks = range(slot["start_tick"], slot["end_tick"])
            if not ticks or slot["end_tick"] - 1 not in positions:
                continue
            there = sum(positions[t][npc] == slot["location"] for t in ticks)
            total += 1
            followed += there * 2 >= len(ticks)
    return {"slots": total, "followed": followed, "adherence": ratio(followed, total)}


def affinity_metrics(events: list[Event]) -> dict[str, Any]:
    """How fast opinions move. A pair is directed: what A thinks of B."""
    npcs = next(of_type(events, "run_started")).actors
    pair_count = len(npcs) * (len(npcs) - 1)
    daily: dict[int, float] = defaultdict(float)
    first: dict[tuple[str, str], int] = {}
    last: dict[tuple[str, str], int] = {}
    reflects = list(of_type(events, "reflect"))
    for event in reflects:
        before: dict[str, int] = {}
        after: dict[str, int] = {}
        for change in event.payload["opinion_changes"]:
            before.setdefault(change["npc"], change["old"])
            after[change["npc"]] = change["new"]
        daily[event.tick] += sum(abs(after[npc] - before[npc]) for npc in after)
        for npc in after:
            pair = (event.actors[0], npc)
            first.setdefault(pair, before[npc])
            last[pair] = after[npc]
    net = {pair: last[pair] - first[pair] for pair in last}
    ranked = sorted(net, key=lambda pair: (-abs(net[pair]), pair))[:TOP_PAIRS]
    return {
        "mean_absolute_change_per_day": ratio(
            sum(daily.values()), pair_count * len(daily)
        ),
        "most_changed_pairs": [
            {"from": a, "to": b, "start": first[a, b], "end": last[a, b]}
            for a, b in ranked
            if net[a, b]
        ],
    }


# How a memory can bring a fact to someone, and how the metrics call it.
_VIA = {
    "background": "start",
    "heard": "told",
    "whispered": "whispered",
    "overheard": "overheard",
}


def fact_metrics(events: list[Event]) -> dict[str, Any]:
    """The spread tree of each starting fact, with the words each NPC first got it in.

    An NPC learns a fact with its first memory that carries the fact's seed and comes
    from words (or from the start). Seeing an action caused by the fact does not count.
    """
    facts = {
        event.payload["seed_id"]: {
            "original_text": event.payload["text"],
            "reached": 0,
            "by_via": dict.fromkeys(_VIA.values(), 0),
            "spread": [],
        }
        for event in of_type(events, "fact_given")
    }
    learned: set[tuple[str, str]] = set()
    for event in of_type(events, "memory_added"):
        memory = event.payload["memory"]
        via = _VIA.get(memory["kind"])
        if via is None:
            continue
        for seed in memory["seed_ids"]:
            npc = event.actors[0]
            if seed not in facts or (seed, npc) in learned:
                continue
            learned.add((seed, npc))
            fact = facts[seed]
            fact["reached"] += 1
            fact["by_via"][via] += 1
            fact["spread"].append(
                {
                    "npc": npc,
                    "from": memory["source"],
                    "via": via,
                    "tick": event.tick,
                    "text": memory["content"],
                }
            )
    return facts

"""Intentions, plans, opinions and rumors, computed only from the events of a run."""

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
        if event.type == "god_inspire":
            current = [event.payload["intention"]]
        elif event.type == "reflect":
            current = event.payload["intentions"]
            texts = [intention["text"] for intention in current]
            duplicates += len(texts) - len(set(texts))
        else:
            continue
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
        "inspired_by_god": sum(i["origin"] == "inspired" for i in latest.values()),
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


def rumor_metrics(events: list[Event]) -> dict[str, Any]:
    """The spread tree of each rumor, with every version of its text."""
    rumors = {
        event.payload["rumor_id"]: {
            "seed_id": event.payload["seed_id"],
            "original_text": event.payload["message"],
            "reached": 0,
            "by_via": dict.fromkeys(("god", "told", "whispered", "overheard"), 0),
            "spread": [],
        }
        for event in of_type(events, "god_whisper")
    }
    for event in of_type(events, "rumor_learned"):
        version = event.payload["version"]
        rumor = rumors[version["rumor_id"]]
        rumor["reached"] += 1
        rumor["by_via"][version["via"]] += 1
        rumor["spread"].append(
            {
                "npc": version["holder"],
                "from": version["learned_from"],
                "via": version["via"],
                "tick": version["tick"],
                "text": version["text"],
            }
        )
    return rumors

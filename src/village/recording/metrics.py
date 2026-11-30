"""Emergence metrics, computed only from the events of a run."""

from collections import Counter, defaultdict
from collections.abc import Iterator
from typing import Any

from village.models.provenance import bucket_of
from village.models.records import Event

BUCKETS = ("seeded", "exposed", "emergent")
TOP_PAIRS = 5


def ratio(part: float, whole: float) -> float | None:
    """A rounded share, or None when there is nothing to divide by."""
    return round(part / whole, 3) if whole else None


def gathering_metrics(events: list[Event]) -> dict[str, Any]:
    """How many gatherings, where they came from, and who showed up."""
    proposed = [e.payload["gathering"] for e in _of(events, "gathering_proposed")]
    ended = {
        e.payload["gathering_id"]: e.payload for e in _of(events, "gathering_ended")
    }
    came = invited = held = accidental = 0
    details = []
    for gathering in proposed:
        detail = {
            key: gathering[key]
            for key in ("id", "host", "purpose", "location", "day", "time_of_day")
        }
        detail["origin"] = _bucket(gathering)
        detail["attendees"] = None  # the run stopped before it was over
        if gathering["id"] in ended:
            end, host = ended[gathering["id"]], gathering["host"]
            present = [a["npc"] for a in end["attendees"]]
            knew = [a["npc"] for a in end["attendees"] if a["knew_about_it"]]
            guests = [npc for npc in knew if npc != host]
            came += len(guests)
            invited += len(guests) + len([n for n in end["absent"] if n != host])
            accidental += len(present) - len(knew)
            held += len(present) >= 2
            detail["attendees"] = present
        details.append(detail)
    return {
        "proposed": len(proposed),
        "by_origin": _by_bucket(proposed),
        "held": held,
        "not_reached": len(proposed) - len(ended),
        "attendance_rate": ratio(came, invited),
        "accidental_attendees": accidental,
        "details": details,
    }


def intention_metrics(events: list[Event]) -> dict[str, Any]:
    """Intentions formed, their origin, and how many led to an action."""
    last_waking = _last_waking_tick(events)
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
        for e in _of(events, "action")
        if e.payload["outcome"] == "executed"
        and e.payload["executed"]["type"] != "continue"
    }
    # Nothing can be done about an intention formed during the last night.
    had_a_chance = [i for i, tick in formed_at.items() if tick <= last_waking]
    by_origin = _by_bucket(list(latest.values()))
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
    # Positions at the start of tick t+1 are those at the end of tick t.
    positions = {e.tick: e.payload["positions"] for e in _of(events, "tick_started")}
    followed = total = 0
    for event in _of(events, "reflect"):
        npc = event.actors[0]
        for slot in event.payload["plan"]:
            ticks = range(slot["start_tick"], slot["end_tick"])
            if not ticks or slot["end_tick"] not in positions:
                continue
            there = sum(positions[t + 1][npc] == slot["location"] for t in ticks)
            total += 1
            followed += there * 2 >= len(ticks)
    return {"slots": total, "followed": followed, "adherence": ratio(followed, total)}


def confrontation_metrics(events: list[Event]) -> dict[str, Any]:
    """Confrontations and their origin."""
    payloads = [event.payload for event in _of(events, "confront_start")]
    return {"count": len(payloads), "by_origin": _by_bucket(payloads)}


def affinity_metrics(events: list[Event]) -> dict[str, Any]:
    """How fast opinions move. A pair is directed: what A thinks of B."""
    npcs = next(_of(events, "run_started")).actors
    pair_count = len(npcs) * (len(npcs) - 1)
    daily: dict[int, float] = defaultdict(float)
    first: dict[tuple[str, str], int] = {}
    last: dict[tuple[str, str], int] = {}
    reflects = list(_of(events, "reflect"))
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
            "spread": [],
        }
        for event in _of(events, "god_whisper")
    }
    for event in _of(events, "rumor_learned"):
        version = event.payload["version"]
        rumor = rumors[version["rumor_id"]]
        rumor["reached"] += 1
        rumor["spread"].append(
            {
                "npc": version["holder"],
                "from": version["learned_from"],
                "tick": version["tick"],
                "text": version["text"],
            }
        )
    return rumors


def _of(events: list[Event], type: str) -> Iterator[Event]:
    return (event for event in events if event.type == type)


def _bucket(thing: dict[str, Any]) -> str:
    return bucket_of(thing["seed_ids"], thing["exposed_seed_ids"])


def _by_bucket(things: list[dict[str, Any]]) -> dict[str, int]:
    counts = Counter(_bucket(thing) for thing in things)
    return {bucket: counts[bucket] for bucket in BUCKETS}


def _last_waking_tick(events: list[Event]) -> int:
    waking = [
        event.tick
        for event in _of(events, "tick_started")
        if event.payload["time_of_day"] != "night"
    ]
    return max(waking, default=-1)

"""Small helpers shared by the metrics. They only read events."""

from collections import Counter
from collections.abc import Iterator
from typing import Any

from village.models.provenance import bucket_of
from village.models.records import Event

BUCKETS = ("seeded", "exposed", "emergent")


def ratio(part: float, whole: float) -> float | None:
    """A rounded share, or None when there is nothing to divide by."""
    return round(part / whole, 3) if whole else None


def of_type(events: list[Event], type: str) -> Iterator[Event]:
    """Events of one type."""
    return (event for event in events if event.type == type)


def origin(thing: dict[str, Any]) -> str:
    """Bucket of anything with the two seed lists."""
    return bucket_of(thing["seed_ids"], thing["exposed_seed_ids"])


def count_origins(things: list[dict[str, Any]]) -> dict[str, int]:
    """How many things fall in each bucket."""
    counts = Counter(origin(thing) for thing in things)
    return {bucket: counts[bucket] for bucket in BUCKETS}


def waking_ticks(events: list[Event]) -> list[int]:
    """Ticks that are not at night."""
    return [
        event.tick
        for event in of_type(events, "tick_started")
        if event.payload["time_of_day"] != "night"
    ]


def waking_positions(events: list[Event]) -> dict[int, dict[str, str]]:
    """Where everybody is at the end of each waking tick: tick -> NPC -> location."""
    # Positions at the start of tick t+1 are those at the end of tick t.
    starts = {e.tick: e.payload["positions"] for e in of_type(events, "tick_started")}
    return {t: starts[t + 1] for t in waking_ticks(events) if t + 1 in starts}

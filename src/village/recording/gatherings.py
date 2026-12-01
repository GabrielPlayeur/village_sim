"""Detect spontaneous gatherings afterwards, from the events of a run.

A gathering is 3 or more NPCs who stay together for 2 or more consecutive ticks, at a
place that is not the workplace of most of them, when at least 2 of them have a reason to
be there: a line naming the place that they said or heard during the previous day, or a
slot of their plan.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from village.models.provenance import provenance
from village.models.records import Event
from village.recording.common import count_origins, of_type, origin, waking_positions

MIN_PEOPLE = 3
MIN_TICKS = 2
MIN_WITH_EVIDENCE = 2
LOOKBACK = 24  # ticks


@dataclass
class Episode:
    """The same 3 or more people stay together; others may come and go."""

    location: str
    start: int
    groups: list[set[str]]  # who is there at the end of each tick

    @property
    def end(self) -> int:
        """Last tick of the episode."""
        return self.start + len(self.groups) - 1

    @property
    def attendees(self) -> list[str]:
        """Those who stayed for at least two ticks in a row."""
        pairs = zip(self.groups, self.groups[1:])
        return sorted(set().union(*[before & after for before, after in pairs]))


@dataclass
class _Evidence:
    """Why people may have come. `causes` and `visible` are god seeds."""

    people: set[str] = field(default_factory=set)
    lines: list[str] = field(default_factory=list)  # call ids
    plan_slots: int = 0
    causes: list[str] = field(default_factory=list)
    visible: list[str] = field(default_factory=list)

    def add_seeds(self, thing: dict[str, Any]) -> None:
        self.causes += thing["seed_ids"]
        self.visible += thing["exposed_seed_ids"]


def gathering_metrics(events: list[Event]) -> dict[str, Any]:
    """Emergent gatherings with their origin, next to plain co-presence."""
    start = next(of_type(events, "run_started")).payload
    episodes = find_episodes(events)
    elsewhere = [e for e in episodes if not _is_work(e, start["npcs"])]
    found = []
    for episode in elsewhere:
        evidence = _evidence(events, episode, start)
        if len(evidence.people) < MIN_WITH_EVIDENCE:
            continue
        seeds = provenance(evidence.causes, evidence.visible).model_dump()
        found.append(
            {
                "location": episode.location,
                "start_tick": episode.start,
                "end_tick": episode.end,
                "attendees": episode.attendees,
                "with_evidence": sorted(evidence.people),
                "lines": evidence.lines,
                "plan_slots": evidence.plan_slots,
                "origin": origin(seeds),
                **seeds,
            }
        )
    return {
        "count": len(found),
        "by_origin": count_origins(found),
        "co_presence_episodes": len(episodes),
        "at_work": len(episodes) - len(elsewhere),
        "without_evidence": len(elsewhere) - len(found),
        "details": found,
    }


def find_episodes(events: list[Event]) -> list[Episode]:
    """All the times 3 or more people stayed together, in chronological order."""
    episodes = []
    running: dict[str, Episode] = {}
    for tick, where in sorted(waking_positions(events).items()):
        groups: dict[str, set[str]] = defaultdict(set)
        for npc, location in where.items():
            groups[location].add(npc)
        previous, running = running, {}
        for location, group in groups.items():
            if len(group) < MIN_PEOPLE:
                continue
            episode = previous.get(location)
            follows = episode is not None and episode.end == tick - 1
            if not follows or len(episode.groups[-1] & group) < MIN_PEOPLE:
                episode = Episode(location, tick, [])
                episodes.append(episode)
            episode.groups.append(group)
            running[location] = episode
    return [e for e in episodes if len(e.groups) >= MIN_TICKS]


def names_place(text: str, place: str, name: str, pronoun: str | None) -> bool:
    """Does a line name a place? `pronoun` is "my" or "your" if a house is theirs."""
    phrases = [place.replace("_", " "), name.removeprefix("the ")]
    if pronoun is not None:
        phrases += [f"{pronoun} {word}" for word in ("house", "home", "place")]
    pattern = "|".join(re.escape(phrase) for phrase in phrases)
    return re.search(rf"\b({pattern})\b", text, re.IGNORECASE) is not None


def _is_work(episode: Episode, npcs: dict[str, Any]) -> bool:
    people = episode.attendees
    at_work = [n for n in people if npcs[n]["workplace"] == episode.location]
    return len(at_work) * 2 > len(people)


def _evidence(
    events: list[Event], episode: Episode, start: dict[str, Any]
) -> _Evidence:
    evidence, people = _Evidence(), set(episode.attendees)
    exposed = {
        e.payload["conversation_id"]: e.payload["exposed_seed_ids"]
        for e in of_type(events, "conversation_started")
    }
    moves: dict[str, dict[str, Any]] = {}
    for event in events:
        if event.tick > episode.end:
            break
        payload = event.payload
        if event.type == "utterance" and _is_invitation(event, episode, start):
            concerned = people & {*event.actors, *payload["overheard_by"]}
            if concerned:
                evidence.people |= concerned
                evidence.lines.append(payload["call_id"])
                evidence.causes += payload["seed_ids"]
                evidence.visible += exposed.get(payload["conversation_id"], [])
        elif event.type == "reflect" and event.actors[0] in people:
            _add_plan(evidence, event, episode)
        elif event.type == "action" and _is_move_to(payload, episode.location):
            moves[event.actors[0]] = payload  # the last one is what brought them
    for npc in sorted(people & set(moves)):
        evidence.add_seeds(moves[npc])
    return evidence


def _is_invitation(event: Event, episode: Episode, start: dict[str, Any]) -> bool:
    if not episode.start - LOOKBACK <= event.tick < episode.start:
        return False
    owners = {npc: card["home"] for npc, card in start["npcs"].items()}
    is_house = episode.location in start["houses"]
    pronoun = None
    if is_house and owners[event.actors[0]] == episode.location:
        pronoun = "my"
    elif is_house and owners[event.actors[1]] == episode.location:
        pronoun = "your"
    name = start["locations"][episode.location]
    return names_place(event.payload["text"], episode.location, name, pronoun)


def _add_plan(evidence: _Evidence, event: Event, episode: Episode) -> None:
    intentions = {i["id"]: i for i in event.payload["intentions"]}
    for slot in event.payload["plan"]:
        is_there = slot["location"] == episode.location
        overlaps = (
            slot["start_tick"] <= episode.end and slot["end_tick"] > episode.start
        )
        if is_there and overlaps:
            evidence.people.add(event.actors[0])
            evidence.plan_slots += 1
            if slot["intention_id"] in intentions:
                evidence.add_seeds(intentions[slot["intention_id"]])


def _is_move_to(payload: dict[str, Any], location: str) -> bool:
    executed = payload["executed"]
    return (
        payload["outcome"] == "executed"
        and executed["type"] == "go_to"
        and executed["location"] == location
    )

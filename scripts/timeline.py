"""Read a run as a story, from its logs alone, until the graphic replay exists.

Examples:
  python scripts/timeline.py runs/<run>                     # the whole run
  python scripts/timeline.py runs/<run> --day 2 --npc mara  # what Mara did and heard on day 2
  python scripts/timeline.py runs/<run> --talk              # conversations only
  python scripts/timeline.py runs/<run> --reading > transcript.txt  # talk and reflections
  python scripts/timeline.py runs/<run> --memories --npc tom  # with what Tom remembered

Each line is one event of events.jsonl: moves, tasks, conversations (whispers marked),
nightly reflections (opinions that changed, intentions, plan). Lines about a starting fact
end with its seeds, e.g. [seed_1].
"""

import argparse
import json
from pathlib import Path
from typing import Any

Event = dict[str, Any]
READING = (
    "fact_given",
    "announced",
    "duty_neglected",
    "conversation_started",
    "utterance",
    "conversation_ended",
    "reflect",
)


class Story:
    """Names of people and places, to write readable lines."""

    def __init__(self, run_dir: Path) -> None:
        config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
        self.people = {c["id"]: c["name"] for c in config["characters"]}
        self.places = {loc["id"]: loc["name"] for loc in config["world"]["locations"]}
        self.situation = config["scenario"]["situation"]
        self.event_id = config["scenario"]["name"]

    def who(self, npc: str | None) -> str:
        return self.people.get(npc or "", npc or "?")

    def where(self, place: str | None) -> str:
        return self.places.get(place or "", place or "?")

    def line(self, event: Event, memories: bool) -> str | None:
        """One readable line, or None for events the story does not show."""
        p, actors = event["payload"], event["actors"]
        kind = event["type"]
        seeds = _seeds(p)
        if kind == "fact_given":
            known = ", ".join(map(self.who, actors))
            return f"FACT known by {known}: {p['text']}{seeds}"
        if kind == "announced":
            return f"NEWS for everybody: {p['news']}"
        if kind == "activity_started":
            activity = p["activity"]
            if activity["type"] == "go_to":
                return (
                    f"{self.who(actors[0])} walks to {self.where(activity['location'])}"
                )
            if activity["type"] == "task":
                return (
                    f"{self.who(actors[0])} starts {activity['task']} "
                    f"({activity['task_kind']}, {activity['duration']}h) at "
                    f"{self.where(activity['location'])}{seeds}"
                )
            return None
        if kind == "duty_neglected":
            noticed = ", ".join(map(self.who, p["noticed_by"])) or "nobody"
            return f"NEGLECTED {p['text']} (noticed by {noticed})"
        if kind == "action" and p["outcome"] in ("illegal", "conflict"):
            return f"{self.who(actors[0])} could not {p['requested']['type']} ({p['outcome']})"
        if kind == "conversation_started":
            a, b = map(self.who, actors)
            return f"{a} starts talking to {b} about {p['topic']!r}{seeds}"
        if kind == "conversation_ended" and p.get("summary"):
            return f"  (remembered as: {p['summary']})"
        if kind == "utterance" and p.get("to_everyone"):
            heard = ", ".join(map(self.who, p["heard_by"]))
            return (
                f'  {self.who(actors[0])} to everyone ({heard}): "{p["text"]}"{seeds}'
            )
        if kind == "utterance":
            a, b = map(self.who, actors)
            how = "whispers to" if p["whisper"] else "to"
            heard = p["noticed_by"] if p["whisper"] else p["overheard_by"]
            seen = "seen whispering by" if p["whisper"] else "heard by"
            around = f" ({seen} {', '.join(map(self.who, heard))})" if heard else ""
            return f'  {a} {how} {b}: "{p["text"]}"{around}{seeds}'
        if kind == "reflect":
            return self._reflect(actors[0], p)
        if kind == "sleep_started":
            return f"{self.who(actors[0])} goes to sleep at {self.where(p['location'])}"
        if kind == "memory_added" and memories:
            memory = p["memory"]
            return (
                f"    {self.who(actors[0])} remembers ({memory['kind']}, "
                f"{memory['importance']}): {memory['content']}{_seeds(memory)}"
            )
        return None

    def _reflect(self, npc: str, p: Event) -> str:
        lines = [f"{self.who(npc)} thinks about the day:"]
        for change in p["opinion_changes"]:
            lines.append(
                f"    opinion of {self.who(change['npc'])}: {change['old']:+d} -> "
                f"{change['new']:+d}, {change['note']}"
            )
        for intention in p["intentions"]:
            lines.append(f"    intends: {intention['text']}{_seeds(intention)}")
        for slot in p.get("plan", []):
            company = (
                f" with {self.who(slot['with_npc'])}" if slot.get("with_npc") else ""
            )
            lines.append(
                f"    plan, {slot['time_of_day']}: {slot['activity']}{company} at "
                f"{self.where(slot['location'])}"
            )
        return "\n".join(lines)


def _seeds(payload: dict[str, Any]) -> str:
    seeds = payload.get("seed_ids") or (
        [payload["seed_id"]] if "seed_id" in payload else []
    )
    return f" [{', '.join(seeds)}]" if seeds else ""


def timeline(run_dir: Path, args: argparse.Namespace) -> list[str]:
    """The lines to print."""
    story = Story(run_dir)
    lines = [
        f"Event {story.event_id}. Everybody knows: {story.situation or '(nothing)'}"
    ]
    clock = ""
    with (run_dir / "events.jsonl").open(encoding="utf-8") as events:
        for raw in events:
            event = json.loads(raw)
            if event["type"] == "tick_started":
                p = event["payload"]
                clock = f"--- day {p['day']}, {p['time_of_day']} (tick {event['tick']})"
                day = p["day"]
                continue
            if args.day is not None and (not clock or day != args.day):
                continue
            if (
                args.npc
                and args.npc not in event["actors"]
                and not _hears(event, args.npc)
            ):
                continue
            if args.talk and event["type"] not in (
                "conversation_started",
                "utterance",
                "conversation_ended",
            ):
                continue
            if args.reading and event["type"] not in READING:
                continue
            line = story.line(event, args.memories)
            if line is None:
                continue
            if clock:
                lines.append(clock)
                clock = ""
            lines.append(line)
    return lines


def _hears(event: Event, npc: str) -> bool:
    """A line overheard, a whisper noticed, or a line said to everyone, by this NPC."""
    if event["type"] != "utterance":
        return False
    p = event["payload"]
    return npc in p["overheard_by"] + p["noticed_by"] + p.get("heard_by", [])


def main(argv: list[str] | None = None) -> None:
    """Print the story of a run."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", type=Path)
    parser.add_argument("--day", type=int)
    parser.add_argument("--npc", help="a character id: what they did, said and heard")
    parser.add_argument("--talk", action="store_true", help="conversations only")
    parser.add_argument(
        "--reading",
        action="store_true",
        help="facts, conversations and nightly reflections: a transcript to read",
    )
    parser.add_argument("--memories", action="store_true", help="every new memory too")
    args = parser.parse_args(argv)
    print("\n".join(timeline(args.run, args)))


if __name__ == "__main__":
    main()

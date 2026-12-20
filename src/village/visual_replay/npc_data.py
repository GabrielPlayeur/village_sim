"""What each villager is, thinks of the others and remembers, at any tick of a run."""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from run_data import read_events, read_json
from village.agents.retrieval import retrieve
from village.models.content import RetrievalSettings
from village.models.memory import MemoryEntry


@dataclass(frozen=True)
class Profile:
    name: str
    age: int | None
    role: str
    backstory: str = ""
    routine: str = ""
    goals: tuple[str, ...] = ()
    secret: str = ""


def _memory(fields: dict) -> MemoryEntry:
    """Not validated: old runs have kinds of memory the engine no longer knows."""
    return MemoryEntry.model_construct(**fields)


class RunHistory:
    """The state at the start of the run, plus every change, replayed on demand."""

    def __init__(self, run_dir: Path):
        run_dir = Path(run_dir)
        config = read_json(run_dir / "config.json")
        start = read_json(run_dir / "snapshots" / "start.json").get("npcs", {})
        self._people = {c["id"]: c for c in config.get("characters", [])}
        self._roles = {}
        settings = config.get("scenario", {}).get("settings", {})
        known = RetrievalSettings.model_fields
        self._retrieval = RetrievalSettings(
            **{k: v for k, v in settings.get("retrieval", {}).items() if k in known}
        )

        self._start_opinions = {
            npc: {other: o["affinity"] for other, o in state["opinions"].items()}
            for npc, state in start.items()
        }
        self._start_memories = {
            npc: [_memory(m) for m in state.get("memories", [])]
            for npc, state in start.items()
        }
        self._memories = defaultdict(list)  # npc -> [(tick, MemoryEntry)]
        self._opinions = defaultdict(list)  # npc -> [(tick, changes)]
        for event in read_events(run_dir / "events.jsonl"):
            kind, tick, payload = event["type"], event["tick"], event["payload"]
            if kind in ("memory_added", "memory_refreshed"):
                entry = _memory(payload["memory"])
                self._memories[event["actors"][0]].append((tick, entry))
            elif kind == "reflect":
                changes = payload.get("opinion_changes", [])
                self._opinions[event["actors"][0]].append((tick, changes))
            elif kind == "run_started":
                self._roles = {n: i["role"] for n, i in payload["npcs"].items()}

    def profile(self, npc: str) -> Profile:
        person = self._people.get(npc, {})
        return Profile(
            name=person.get("name") or npc.capitalize(),
            age=person.get("age"),
            role=person.get("role") or self._roles.get(npc, "?"),
            backstory=person.get("backstory") or "",
            routine=person.get("routine") or "",
            goals=tuple(person.get("goals") or ()),
            secret=person.get("secret") or "",
        )

    def relations(self, npc: str, tick: int) -> list[tuple[str, int]]:
        """(name, affinity from -5 to 5) of everyone the villager knows, best first."""
        opinions = dict(self._start_opinions.get(npc, {}))
        for when, changes in self._opinions.get(npc, []):
            if when <= tick:
                opinions.update({c["npc"]: c["new"] for c in changes})
        named = [(self.profile(other).name, a) for other, a in opinions.items()]
        return sorted(named, key=lambda relation: (-relation[1], relation[0]))

    def memories(self, npc: str, tick: int, count: int = 5) -> list[MemoryEntry]:
        """What counts most at this tick: the engine's score, with no question asked."""
        known = {m.id: m for m in self._start_memories.get(npc, [])}
        for when, entry in self._memories.get(npc, []):
            if when <= tick:
                known.pop(entry.id, None)  # a refreshed memory becomes the latest
                known[entry.id] = entry
        settings = self._retrieval.model_copy(update={"top_k": count})
        return retrieve(
            list(known.values()), "", tick, settings, relevance=lambda *_: 0.0
        )

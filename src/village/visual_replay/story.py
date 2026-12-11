"""A run as the replay tells it: the moments worth showing and the steps through them.

No pygame here. A moment is a tick where something can be seen (someone moves, starts or
stops an activity, talks, an announcement, the end of a day). Its steps are the tick itself,
then every line of every conversation, one conversation after the other, then the end-of-day
cards, one for each villager who changed their mind about the others.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from run_data import read_events, read_json

POSE_FOR_KIND = {
    "work": "work",
    "craft": "craft",
    "rest": "rest",
    "leisure": "leisure",
    "expression": "think",
}

REASONS = {
    "drawn_into_conversation": "was drawn into a conversation",
    "invited": "was invited to talk",
    "taken_along": "was taken along",
    "target_busy": "they were busy",
    "target_not_here": "they were not there",
    "unknown_target": "nobody by that name was around",
    "already_here": "was already there",
    "companion_declined": "the companion declined",
    "companion_busy": "the companion was busy",
    "too_few_listeners": "there were too few listeners",
    "agreed": "agreed to it",
}

ASLEEP = "Asleep for the night."
RECAP_PAGE = 5  # changes on one end-of-day card


def hour_of(tick: int, ticks_per_day: int = 24) -> int:
    """Tick 0 is 06:00."""
    return (6 + tick % ticks_per_day * 24 // ticks_per_day) % 24


def refusal(verb: str, reason: str | None) -> str:
    """Why an action did not happen, in words."""
    if reason:
        why = REASONS.get(reason, reason.replace("_", " "))
    else:
        why = "it did not happen"
    return f"Wanted to {verb}, but {why}."


@dataclass(frozen=True)
class Line:
    speaker: str
    target: str | None
    text: str
    kind: str  # "talk" | "whisper" | "speech"
    emotion: str | None
    noticed: tuple[str, ...]
    overheard: tuple[str, ...]


@dataclass
class Conversation:
    location: str
    participants: set[str]
    lines: list[Line]
    summary: str | None = None


@dataclass(frozen=True)
class Action:
    npc: str
    hour: int
    verb: str
    thought: str
    refused: str | None


@dataclass(frozen=True)
class Change:
    npc: str
    other: str
    old: int
    new: int
    note: str


@dataclass
class Moment:
    tick: int
    day: int
    hour: int
    period: str
    targets: dict[str, str]  # where each villager is once the tick has played
    poses: dict[str, str]
    markers: dict[str, str]
    actions: dict[str, Action]
    banners: list[str]
    conversations: list[Conversation]
    recap: list[Change]


@dataclass(frozen=True)
class Step:
    kind: str  # "tick" | "line" | "recap"
    moment: int
    conversation: int | None = None
    line: int | None = None
    group: int | None = None  # recap steps: which villager's changes


@dataclass
class _Tick:
    """What the events of one tick say, before it becomes a moment."""

    positions: dict[str, str] = field(default_factory=dict)
    day: int | None = None
    period: str = "morning"
    acted: dict[str, list[dict]] = field(default_factory=lambda: defaultdict(list))
    poses: dict[str, str] = field(default_factory=dict)
    thinking: set[str] = field(default_factory=set)
    neglected: set[str] = field(default_factory=set)
    banners: list[str] = field(default_factory=list)
    conversations: dict[str, Conversation] = field(default_factory=dict)
    recap: list[Change] = field(default_factory=list)


class Story:
    def __init__(self, run_dir: Path):
        run_dir = Path(run_dir)
        config = read_json(run_dir / "config.json")
        settings = config.get("scenario", {}).get("settings", {}) or {}
        self.ticks_per_day = settings.get("ticks_per_day") or 24
        self.names = {
            c["id"]: c.get("name") or c["id"].capitalize()
            for c in config.get("characters", [])
            if "id" in c
        }
        self.npcs: dict[str, dict] = {}
        self.locations: dict[str, str] = {}
        self.facts: list[str] = []
        self.moments: list[Moment] = []
        self.steps: list[Step] = []
        self._first_steps: list[int] = []
        self._actions: dict[int, dict[str, Action]] = {}
        self._days: dict[int, int] = {}

        ticks = self._read(run_dir / "events.jsonl")
        self._build(ticks)

    # ------------------------------------------------------------ words

    def name(self, npc: str | None) -> str:
        if not npc:
            return "someone"
        return self.names.get(npc) or npc.capitalize()

    def _place(self, location: str | None) -> str:
        if not location:
            return "somewhere"
        return self.locations.get(location) or location.replace("_", " ")

    def _doing(self, move: dict) -> str:
        """The action as it goes on: "going to the bakery"."""
        kind = move.get("type")
        if kind == "go_to":
            place = f"going to {self._place(move.get('location'))}"
            return f"{place} to find {self.name(move['target'])}" if move.get("target") else place
        if kind == "talk_to":
            return f"talking to {self.name(move.get('target'))}"
        if kind == "do_task":
            return move.get("task") or "working"
        if kind == "continue":
            return "carrying on"
        return (kind or "doing something").replace("_", " ")

    def _wanted(self, move: dict) -> str:
        """The action as something wanted: "talk to Gosha"."""
        kind = move.get("type")
        if kind == "go_to":
            if move.get("target") and not move.get("location"):
                return f"go and find {self.name(move['target'])}"
            return f"go to {self._place(move.get('location'))}"
        if kind == "talk_to":
            return f"talk to {self.name(move.get('target'))}"
        if kind == "do_task":
            return f"start {move.get('task') or 'working'}"
        if kind == "continue":
            return "carry on"
        return (kind or "do something").replace("_", " ")

    # ------------------------------------------------------------ reading

    def _read(self, path: Path) -> dict[int, _Tick]:
        ticks: dict[int, _Tick] = {}
        poses: dict[str, tuple[str, int]] = {}  # npc -> (pose, tick it started)
        self._pose_start: dict[tuple[int, str], int] = {}
        conversations: dict[str, Conversation] = {}
        current = None

        def close(tick):
            if tick is not None:
                ticks[tick].poses = {npc: pose for npc, (pose, _) in poses.items()}
                for npc, (_, started) in poses.items():
                    self._pose_start[(tick, npc)] = started

        for event in read_events(path):
            tick, kind = event.get("tick", 0), event.get("type")
            payload, actors = event.get("payload") or {}, event.get("actors") or []
            if tick != current:
                close(current)
                current = tick
            t = ticks.setdefault(tick, _Tick())
            who = actors[0] if actors else None

            if kind == "run_started":
                self.npcs = payload.get("npcs") or {}
                self.locations = payload.get("locations") or {}
            elif kind == "fact_given":
                self.facts.append(payload.get("text", ""))
            elif kind == "tick_started":
                t.positions = dict(payload.get("positions") or {})
                t.day = payload.get("day")
                t.period = payload.get("time_of_day") or "morning"
            elif kind == "action" and who:
                t.acted[who].append(payload)
            elif kind == "activity_started" and who:
                activity = payload.get("activity") or {}
                if activity.get("type") == "task":
                    pose = POSE_FOR_KIND.get(activity.get("task_kind"), "work")
                    poses[who] = (pose, tick)
                elif activity.get("type") == "sleep":
                    poses[who] = ("sleep", tick)
                else:
                    poses.pop(who, None)
            elif kind == "sleep_started" and who:
                if poses.get(who, ("",))[0] != "sleep":
                    poses[who] = ("sleep", tick)
            elif kind == "activity_ended" and who:
                poses.pop(who, None)
            elif kind == "activity_interrupted" and who:
                if not payload.get("continued"):
                    poses.pop(who, None)
            elif kind == "examined" and who:
                t.thinking.add(who)
                thing, finding = payload.get("thing", "something"), payload.get("finding", "")
                t.banners.append(f"{self.name(who)} examines {thing}: {finding}")
            elif kind == "announced":
                t.banners.append(payload.get("news", ""))
            elif kind == "duty_neglected":
                t.banners.append(payload.get("text", ""))
                if who:
                    t.neglected.add(who)
            elif kind == "utterance" and who:
                self._utterance(t, conversations, event, payload, actors)
            elif kind == "conversation_ended":
                conversation = conversations.get(payload.get("conversation_id"))
                if conversation is not None:
                    conversation.summary = payload.get("summary") or None
            elif kind == "reflect" and who:
                for change in payload.get("opinion_changes") or []:
                    t.recap.append(
                        Change(
                            who,
                            change.get("npc", "?"),
                            change.get("old", 0),
                            change.get("new", 0),
                            change.get("note", ""),
                        )
                    )
        close(current)
        return ticks

    def _utterance(self, t, conversations, event, payload, actors):
        cid = payload.get("conversation_id")
        speaker = actors[0]
        target = actors[1] if cid and len(actors) >= 2 else None
        if payload.get("whisper"):
            kind = "whisper"
        else:
            kind = "talk" if cid else "speech"
        key = cid or f"speech_{event.get('seq')}"
        conversation = t.conversations.get(key)
        if conversation is None:
            conversation = Conversation(payload.get("location") or "", set(), [])
            t.conversations[key] = conversation
            if cid:
                conversations[cid] = conversation
        conversation.participants.update([speaker] + ([target] if target else []))
        conversation.lines.append(
            Line(
                speaker,
                target,
                payload.get("text") or "",
                kind,
                payload.get("emotion"),
                tuple(payload.get("noticed_by") or ()),
                tuple(payload.get("overheard_by") or ()),
            )
        )

    # ------------------------------------------------------------ building

    def _merge(self, tick: int, npc: str, payloads: list[dict]) -> Action:
        """The last action of the tick, with the last refused one, if any, as a "Wanted to"."""
        last = payloads[-1]
        move = last.get("executed") or last.get("requested") or {}
        refused = None
        for payload in reversed(payloads):
            if payload.get("outcome") != "executed":
                wanted = self._wanted(payload.get("requested") or {})
                refused = refusal(wanted, payload.get("reason"))
                break
        hour = hour_of(tick, self.ticks_per_day)
        return Action(npc, hour, self._doing(move), last.get("thought") or "", refused)

    @staticmethod
    def _end_positions(t: _Tick, following: _Tick | None) -> dict[str, str]:
        """Where the villagers are once the tick has played: the engine moves them during
        the tick, before its conversations. The next tick's start says it; on the last
        tick, the moves of this one do."""
        if following is not None and following.positions:
            return dict(following.positions)
        end = dict(t.positions)
        for npc, payloads in t.acted.items():
            for payload in payloads:
                move = payload.get("executed") or {}
                if payload.get("outcome") == "executed" and move.get("type") == "go_to":
                    end[npc] = move.get("location") or end.get(npc)
        return end

    def _build(self, ticks: dict[int, _Tick]):
        day = 1
        previous_positions, previous_poses, previous_targets = None, {}, {}
        order = sorted(ticks)
        for i, tick in enumerate(order):
            t = ticks[tick]
            day = t.day or day
            self._days[tick] = day
            acted = {npc: self._merge(tick, npc, p) for npc, p in t.acted.items() if p}
            self._actions[tick] = acted

            following = ticks[order[i + 1]] if i + 1 < len(order) else None
            positions = self._end_positions(t, following) if t.positions else {}
            moved = previous_positions is None or (
                positions and positions != previous_positions
            )
            changed = t.poses != previous_poses
            if positions:
                previous_positions = positions
            previous_poses = t.poses
            if not (moved or changed or t.conversations or t.banners or t.recap):
                continue

            conversations = list(t.conversations.values())
            targets = dict(previous_positions or {})
            for conversation in conversations:
                for npc in conversation.participants:
                    if conversation.location:
                        targets[npc] = conversation.location

            poses = dict(t.poses)
            for npc in t.thinking:
                poses[npc] = "think"

            actions = dict(acted)
            for npc, pose in poses.items():
                if npc in actions:
                    continue
                started = self._pose_start.get((tick, npc))
                carried = self._actions.get(started, {}).get(npc)
                if carried is not None:
                    actions[npc] = carried
                elif pose == "sleep":
                    hour = hour_of(tick, self.ticks_per_day)
                    actions[npc] = Action(npc, hour, "sleeping", ASLEEP, None)

            talking = {n for c in conversations for n in c.participants}
            markers = {}
            for npc, where in targets.items():
                if npc in poses:
                    markers[npc] = poses[npc]
                elif npc in talking:
                    markers[npc] = "talk"
                elif previous_targets and previous_targets.get(npc) != where:
                    markers[npc] = "walk"
            for npc in t.neglected:
                markers[npc] = "duty"
            for conversation in conversations:
                for line in conversation.lines:
                    for npc in line.noticed:
                        markers[npc] = "noticed"
            previous_targets = targets

            index = len(self.moments)
            self.moments.append(
                Moment(
                    tick=tick,
                    day=day,
                    hour=hour_of(tick, self.ticks_per_day),
                    period=t.period,
                    targets=targets,
                    poses=poses,
                    markers=markers,
                    actions=actions,
                    banners=[b for b in t.banners if b],
                    conversations=conversations,
                    recap=list(t.recap),
                )
            )
            self._first_steps.append(len(self.steps))
            self.steps.append(Step("tick", index))
            for c, conversation in enumerate(conversations):
                for li in range(len(conversation.lines)):
                    self.steps.append(Step("line", index, c, li))
            for group in range(len(self._groups(t.recap))):
                self.steps.append(Step("recap", index, group=group))

    # ------------------------------------------------------------ questions

    @staticmethod
    def _groups(changes: list[Change]) -> list[tuple[str, list[Change]]]:
        """The changes by villager, in the order they reflected, at most RECAP_PAGE a card."""
        groups: dict[str, list[Change]] = {}
        for change in changes:
            groups.setdefault(change.npc, []).append(change)
        return [
            (npc, mine[i : i + RECAP_PAGE])
            for npc, mine in groups.items()
            for i in range(0, len(mine), RECAP_PAGE)
        ]

    def recap_of(self, step: Step) -> tuple[str, list[Change]]:
        """The villager of a recap step, and how they changed their mind."""
        return self._groups(self.moments[step.moment].recap)[step.group or 0]

    def first_step(self, moment: int) -> int:
        return self._first_steps[moment]

    def conversation_end(self, index: int) -> int:
        """The step of the last line of this step's conversation; the step itself otherwise."""
        step = self.steps[index]
        if step.kind != "line":
            return index
        end = index
        while end + 1 < len(self.steps):
            following = self.steps[end + 1]
            if following.kind != "line" or following.moment != step.moment:
                break
            if following.conversation != step.conversation:
                break
            end += 1
        return end

    def actions_of(self, npc: str, tick: int) -> list[Action]:
        """What the villager did that day up to this tick, newest first."""
        day = self._days.get(tick)
        if day is None:
            earlier = [t for t in self._days if t <= tick]
            day = self._days[max(earlier)] if earlier else 1
        return [
            self._actions[t][npc]
            for t in sorted(self._actions, reverse=True)
            if t <= tick and self._days.get(t) == day and npc in self._actions[t]
        ]

"""Look inside teacher runs: cost, plans, walks, joint actions, conversations, one NPC's days.

Examples:
  python scripts/analyse_run.py runs/pilot/<run>                     # every section
  python scripts/analyse_run.py runs/pilot/<new> runs/pilot/<old> --only cost walks
  python scripts/analyse_run.py runs/pilot/<run> --trace hilda --days 4 5

behaviour_report.py gives one column of headline numbers per run; this script explains
them. Each section is a function that takes a Run and returns plain data (dicts, lists),
so a notebook or another script can import it:

    from analyse_run import Run, walks
    walks(Run.load(Path("runs/pilot/<run>")))

Sections:
- cost: where the money goes, per task, per day and per kind of token (uncached prompt,
  cached prompt, completion; prices fitted on the billed cost of each call);
- plans: are the evening plans followed (being at the slot's place half its hours), do
  they meet the person they name, what NPCs choose when a slot starts;
- walks: who decides the walks (alone, leading a group, taken along), walks back to where
  one came from, walks that chase a person, what comes right after a walk;
- groups: joint walks and tasks, their size, invitations and how they end;
- talks: conversation lengths and endings, new words per line, most repeated phrases,
  lines said to everyone;
- trace (with --trace NPC): what one NPC decided, said aloud and started, hour by hour.
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

TICKS_PER_DAY = 24
STOPWORDS = set(
    "the a an and to of i you he she it in on at is was be that this for with my your me "
    "not but what so we they his her him do have will".split()
)


@dataclass
class Run:
    """The logs of one run, read once."""

    name: str
    events: list[dict[str, Any]]
    calls: list[dict[str, Any]]
    config: dict[str, Any]
    # (npc, memory id) -> last version of the memory (a refresh makes it recent again
    # and merges seeds), from the whole run: --days must not hide old memories.
    memories: dict[tuple[str, str], dict[str, Any]]

    @classmethod
    def load(cls, run_dir: Path, days: list[int] | None = None) -> "Run":
        """A run, or only the given days of it (from 1)."""

        def keep(record: dict[str, Any]) -> bool:
            return days is None or day_of(record["tick"]) in days

        events = [json.loads(line) for line in (run_dir / "events.jsonl").open()]
        calls = [json.loads(line) for line in (run_dir / "calls.jsonl").open()]
        config = json.loads((run_dir / "config.json").read_text())
        name = run_dir.name
        memories = {
            (e["actors"][0], e["payload"]["memory"]["id"]): e["payload"]["memory"]
            for e in events
            if e["type"] in ("memory_added", "memory_refreshed")
        }
        return cls(
            name,
            list(filter(keep, events)),
            list(filter(keep, calls)),
            config,
            memories,
        )

    def of_type(self, kind: str) -> list[dict[str, Any]]:
        return [e for e in self.events if e["type"] == kind]

    def positions(self) -> dict[int, dict[str, str]]:
        """Where everybody is at the start of each tick."""
        return {
            e["tick"]: e["payload"]["positions"] for e in self.of_type("tick_started")
        }

    def usual_places(self, npc: str) -> set[str]:
        """The NPC's home and workplace."""
        roles = self.config["roles"]
        roles = {r["id"]: r for r in roles} if isinstance(roles, list) else roles
        role = next(c["role"] for c in self.config["characters"] if c["id"] == npc)
        house = next(
            r["house"]
            for r in self.config["village"]["residents"]
            if r["character"] == npc
        )
        return {house, roles.get(role, {}).get("workplace")} - {None}


def day_of(tick: int) -> int:
    return tick // TICKS_PER_DAY + 1


def share(part: int, whole: int) -> str:
    return f"{part} ({part / whole:.0%})" if whole else str(part)


def cost(run: Run) -> dict[str, Any]:
    """Cost per task and per day, and the share of each kind of token."""
    total = sum(c["cost_usd"] or 0 for c in run.calls)
    per_task: dict[str, list[float]] = defaultdict(lambda: [0, 0.0, 0, 0])
    per_day: dict[int, list[float]] = defaultdict(lambda: [0, 0.0])
    for call in run.calls:
        task = per_task[call["task"]]
        task[0] += 1
        task[1] += call["cost_usd"] or 0
        task[2] += call["prompt_tokens"] or 0
        task[3] += call["cached_tokens"] or 0
        day = per_day[day_of(call["tick"])]
        day[0] += 1
        day[1] += call["cost_usd"] or 0
    tokens = [_token_kinds(c) for c in run.calls]
    prices = _fit_prices(tokens, [c["cost_usd"] or 0 for c in run.calls])
    spent = [sum(t[k] for t in tokens) * prices[k] for k in range(3)]
    return {
        "total_usd": round(total, 4),
        "per_task": {
            task: {
                "calls": int(n),
                "cost": f"{usd:.4f} ({usd / (total or 1):.0%})",
                "mean_prompt": int(prompt // n),
                "cached_share": f"{cached / prompt:.0%}" if prompt else "-",
            }
            for task, (n, usd, prompt, cached) in per_task.items()
        },
        "per_day": {
            day: f"{int(n)} calls, {usd:.4f}"
            for day, (n, usd) in sorted(per_day.items())
        },
        "usd_per_million": dict(
            zip(
                ("uncached", "cached", "completion"),
                (round(p * 1e6, 3) for p in prices),
            )
        ),
        "cost_share": dict(
            zip(
                ("uncached", "cached", "completion"),
                (f"{s / (sum(spent) or 1):.0%}" for s in spent),
            )
        ),
    }


def _token_kinds(call: dict[str, Any]) -> tuple[int, int, int]:
    cached = call["cached_tokens"] or 0
    return (call["prompt_tokens"] or 0) - cached, cached, call["completion_tokens"] or 0


def _fit_prices(x: list[tuple[int, int, int]], y: list[float]) -> list[float]:
    """Least squares prices per token of the three kinds (normal equations, Cramer)."""
    a = [[sum(r[i] * r[j] for r in x) for j in range(3)] for i in range(3)]
    b = [sum(r[i] * v for r, v in zip(x, y)) for i in range(3)]

    def det(m: list[list[float]]) -> float:
        return (
            m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
        )

    d = det(a)
    if not d:
        return [0.0, 0.0, 0.0]
    columns = [
        [[b[i] if j == k else a[i][j] for j in range(3)] for i in range(3)]
        for k in range(3)
    ]
    return [det(m) / d for m in columns]


def plans(run: Run) -> dict[str, Any]:
    """How the evening plans are followed the next day."""
    positions = run.positions()
    slots: Counter[str] = Counter()
    met: Counter[str] = Counter()
    start_of: dict[tuple[str, int], dict[str, Any]] = {}
    for event in run.of_type("reflect"):
        npc = event["actors"][0]
        for slot in event["payload"]["plan"]:
            start_of[(npc, slot["start_tick"])] = slot
            ticks = [
                t
                for t in range(slot["start_tick"], slot["end_tick"])
                if t + 1 in positions
            ]
            if not ticks:
                continue
            place = (
                "usual" if slot["location"] in run.usual_places(npc) else "elsewhere"
            )
            there = sum(positions[t + 1][npc] == slot["location"] for t in ticks)
            slots[f"{place} slots"] += 1
            slots[f"{place} followed"] += there * 2 >= len(ticks)
            slots["serve an intention"] += slot["intention_id"] is not None
            if slot["with_npc"]:
                together = sum(
                    positions[t + 1][npc] == positions[t + 1][slot["with_npc"]]
                    for t in ticks
                )
                met["slots with a person"] += 1
                met["met at least once"] += together > 0
                met["together half the slot"] += together * 2 >= len(ticks)
    chosen: Counter[str] = Counter()
    for event in run.of_type("action"):
        payload = event["payload"]
        if not any(t["type"] == "plan_slot" for t in payload["triggers"]):
            continue
        npc = event["actors"][0]
        slot = start_of.get((npc, event["tick"]))
        asked = payload["requested"] or {}
        if slot is None:
            continue
        here = positions.get(event["tick"], {}).get(npc) == slot["location"]
        if asked.get("type") == "go_to":
            chosen[
                "go_to the slot's place"
                if asked.get("location") == slot["location"]
                else "go_to elsewhere"
            ] += 1
        else:
            chosen[
                f"{asked.get('type')} {'at' if here else 'away from'} the slot's place"
            ] += 1
        chosen[f"outcome {payload['outcome']}"] += 1
    dropped = Counter(
        reason
        for event in run.of_type("reflect")
        for reason, n in event["payload"]["dropped"].items()
        for _ in range(n)
    )
    return {
        "slots": dict(slots),
        "with a person": dict(met),
        "chosen when a slot starts": dict(chosen.most_common()),
        "dropped by reflect": dict(dropped.most_common()),
    }


def walks(run: Run) -> dict[str, Any]:
    """Who decides the walks, and what they are for."""
    started = [
        e
        for e in run.of_type("activity_started")
        if e["payload"]["activity"]["type"] == "go_to"
    ]
    who: Counter[str] = Counter()
    for event in started:
        activity, npc = event["payload"]["activity"], event["actors"][0]
        intention = activity.get("intention_id") or ""
        if intention and f"_{npc}_" not in intention:
            who["taken along by another"] += 1
        elif activity.get("companions"):
            who["leading a group"] += 1
        else:
            who["alone, own choice"] += 1
    positions = run.positions()
    back = sum(
        any(
            positions.get(e["tick"] + k, {}).get(e["actors"][0])
            == positions.get(e["tick"], {}).get(e["actors"][0])
            for k in (2, 3)
        )
        for e in started
    )
    actions = run.of_type("action")
    own = [
        a for a in actions if (a["payload"]["requested"] or {}).get("type") == "go_to"
    ]
    names = [c["name"] for c in run.config["characters"]]
    chasing = sum(
        any(n in (a["payload"].get("thought") or "") for n in names) for a in own
    )
    by_npc: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for action in actions:
        by_npc[action["actors"][0]].append(action)
    after: Counter[str] = Counter()
    for npc_actions in by_npc.values():
        for action, following in pairwise(npc_actions):
            if action in own and action["payload"]["outcome"] == "executed":
                after[_outcome(following)] += 1
    return {
        "walk hours": len(started),
        "decided by": {k: share(v, len(started)) for k, v in who.most_common()},
        "back where they came from within 3h": share(back, len(started)),
        "own walks whose thought names a person": share(chasing, len(own)),
        "next decision after an own walk": dict(after.most_common(10)),
    }


def _outcome(action: dict[str, Any]) -> str:
    payload = action["payload"]
    kind = (payload["requested"] or {}).get("type")
    reason = f"/{payload['reason']}" if payload.get("reason") else ""
    return f"{kind} -> {payload['outcome']}{reason}"


def groups(run: Run) -> dict[str, Any]:
    """Joint walks and tasks, and invitations."""
    actions = run.of_type("action")
    joint = [a for a in actions if (a["payload"]["requested"] or {}).get("companions")]
    invited = [
        a
        for a in actions
        if any(t["type"] == "invited" for t in a["payload"]["triggers"])
    ]
    walkers = Counter(
        (e["tick"], e["payload"]["activity"]["location"])
        for e in run.of_type("activity_started")
        if e["payload"]["activity"]["type"] == "go_to"
    )
    return {
        "joint requests": len(joint),
        "by type and companions": {
            f"{t} +{n}": v
            for (t, n), v in Counter(
                (
                    a["payload"]["requested"]["type"],
                    len(a["payload"]["requested"]["companions"]),
                )
                for a in joint
            ).most_common()
        },
        "joint request outcomes": dict(
            Counter(_outcome(a) for a in joint).most_common()
        ),
        "invitations answered": len(invited),
        "invitation outcomes": dict(
            Counter(_outcome(a) for a in invited).most_common()
        ),
        "walkers per walk (same hour, same place)": dict(
            sorted(Counter(walkers.values()).items())
        ),
    }


def talks(run: Run) -> dict[str, Any]:
    """Conversations: length, ending, how much each line adds, repeated phrases."""
    lines = run.of_type("utterance")
    by_conversation: dict[str, list[str]] = defaultdict(list)
    for line in lines:
        if line["payload"].get("conversation_id"):
            by_conversation[line["payload"]["conversation_id"]].append(
                line["payload"]["text"]
            )
    new_words: dict[int, list[float]] = defaultdict(list)
    for said in by_conversation.values():
        seen: set[str] = set()
        for turn, text in enumerate(said, start=1):
            words = {
                w for w in re.findall(r"[a-z']{4,}", text.lower()) if w not in STOPWORDS
            }
            if words:
                new_words[turn].append(len(words - seen) / len(words))
            seen |= words
    phrases: Counter[str] = Counter()
    for line in lines:
        words = re.findall(r"[a-z']+", line["payload"]["text"].lower())
        phrases.update(
            {" ".join(g) for g in zip(words, words[1:], words[2:], words[3:])}
        )
    ended = [e["payload"] for e in run.of_type("conversation_ended")]
    public = [line for line in lines if line["payload"].get("to_everyone")]
    return {
        "conversations": len(by_conversation),
        "lines per conversation": dict(
            sorted(Counter(map(len, by_conversation.values())).items())
        ),
        "ended by": dict(Counter(e["why"] for e in ended).most_common()),
        "share of new words per line": {
            t: f"{sum(v) / len(v):.0%}" for t, v in sorted(new_words.items())
        },
        "most repeated phrases": dict(phrases.most_common(8)),
        "said to everyone": len(public),
        "said to everyone, by speaker": dict(
            Counter(line["actors"][0] for line in public).most_common()
        ),
        "mean hearers of a public line": round(
            sum(len(line["payload"]["heard_by"]) for line in public)
            / (len(public) or 1),
            1,
        ),
    }


def _is_key(memory: dict[str, Any]) -> bool:
    """Knowledge the story needs kept: a scenario fact, or a narrator's finding."""
    return bool(memory["seed_ids"]) or " examined " in f" {memory['content']}"


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z']{3,}", text.lower()) if w not in STOPWORDS}


def _still_known(
    memory: dict[str, Any], call: dict[str, Any], shown: list[dict[str, Any]]
) -> bool:
    """The knowledge, not the memory itself: it often comes back retold by others, in a
    newer memory that outranks the first one. A fact counts if a shown memory carries
    its seed; a finding if most of its words are in the user message."""
    if set(memory["seed_ids"]) & {s for m in shown for s in m["seed_ids"]}:
        return True
    words = _words(memory["content"].split(": ", 1)[-1])
    prompt = _words(call["messages"][-1]["content"])
    return len(words & prompt) >= 0.6 * len(words) if words else False


def memory(run: Run) -> dict[str, Any]:
    """Does memory last? For each day, how old the recalled memories are, and how often
    an NPC who learnt a fact or a finding on an earlier day still has it in its prompt
    (in any words: see _still_known)."""
    recalled: dict[int, Counter[str]] = defaultdict(Counter)
    kept: dict[int, Counter[str]] = defaultdict(Counter)
    for call in run.calls:
        shown = call["context"].get("memories") or []
        if call["task"] not in ("decide", "speak", "reflect") or not shown:
            continue
        day, npc = day_of(call["tick"]), call["npc"]
        for m in shown:
            age = day - day_of(m["tick"])
            recalled[day]["total"] += 1
            recalled[day]["earlier days"] += age > 0
            recalled[day]["2+ days old"] += age > 1
        old_keys = [
            m
            for (who, _), m in run.memories.items()
            if who == npc and _is_key(m) and day_of(m["tick"]) < day
        ]
        if old_keys:
            task = call["task"]
            kept[day][f"{task} calls"] += 1
            kept[day][f"{task} kept"] += any(
                _still_known(m, call, shown) for m in old_keys
            )
    return {
        "recalled from earlier days": {
            d: f"{share(c['earlier days'], c['total'])}, 2+ days: {c['2+ days old']}"
            for d, c in sorted(recalled.items())
        },
        "old fact or finding still in the prompt": {
            d: ", ".join(
                f"{task} {share(c[f'{task} kept'], c[f'{task} calls'])}"
                for task in ("decide", "speak", "reflect")
                if c[f"{task} calls"]
            )
            for d, c in sorted(kept.items())
        },
    }


def trace(run: Run, npc: str) -> list[str]:
    """What one NPC decided, said aloud and started, hour by hour."""
    out = []
    for event in run.events:
        actors, payload = event["actors"], event["payload"]
        when = f"d{day_of(event['tick'])} t{event['tick'] % TICKS_PER_DAY:02}"
        if event["type"] == "action" and actors[0] == npc:
            triggers = ", ".join(t["type"] for t in payload["triggers"]) or "-"
            asked = payload["requested"] or {}
            what = " ".join(
                str(asked[k])
                for k in ("type", "target", "location", "task", "topic", "companions")
                if asked.get(k)
            )
            out.append(
                f"{when} DECIDE [{triggers}] {what} -> {_outcome(event).split(' -> ')[1]}"
            )
            if payload.get("thought"):
                out.append(f"          thought: {payload['thought']}")
        elif event["type"] == "conversation_started" and npc in actors:
            out.append(f"{when} TALK {' & '.join(actors)}: {payload.get('topic')}")
        elif (
            event["type"] == "utterance"
            and actors[0] == npc
            and payload.get("to_everyone")
        ):
            out.append(f"{when} TO EVERYONE: {payload['text']}")
        elif event["type"] == "activity_started" and actors[0] == npc:
            activity = payload["activity"]
            go = activity["type"] == "go_to"
            detail = activity["location"] if go else activity.get("task")
            out.append(f"{when} START {activity['type']} {detail}")
        elif event["type"] == "reflect" and actors[0] == npc:
            for slot in payload["plan"]:
                out.append(
                    f"{when} PLAN d{slot['day']} {slot['time_of_day']} at {slot['location']}"
                    f" with {slot['with_npc']}: {slot['activity']}"
                )
    return out


SECTIONS = {
    "cost": cost,
    "plans": plans,
    "walks": walks,
    "groups": groups,
    "talks": talks,
    "memory": memory,
}


def main(argv: list[str] | None = None) -> None:
    """Print the chosen sections of each run."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path, nargs="+", help="run folders")
    parser.add_argument("--only", nargs="+", choices=SECTIONS, help="sections to print")
    parser.add_argument("--days", type=int, nargs="+", help="only these days (from 1)")
    parser.add_argument(
        "--trace", metavar="NPC", help="hour by hour of one NPC instead"
    )
    args = parser.parse_args(argv)
    for run_dir in args.runs:
        run = Run.load(run_dir, args.days)
        print(f"===== {run.name}")
        if args.trace:
            print("\n".join(trace(run, args.trace)))
            continue
        for name in args.only or SECTIONS:
            print(f"--- {name}")
            for key, value in SECTIONS[name](run).items():
                print(
                    f"  {key}: {json.dumps(value, ensure_ascii=False) if isinstance(value, dict) else value}"
                )


if __name__ == "__main__":
    main()

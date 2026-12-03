"""Compare how NPCs spend their days in several runs, side by side.

Examples:
  python scripts/behaviour_report.py runs/pilot/<before> runs/pilot/<after>
  python scripts/behaviour_report.py runs/pilot/*_rumor_* --day 2    # one day only

One column per run: what NPCs asked to do, what came of it, how their waking hours were
spent, conversations and whispers, how far the facts went, and what it cost. Use it to see
whether a change of the engine or of the prompts made the village more alive, not only more
talkative.
"""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


def _hours(events: list[dict[str, Any]]) -> Counter[str]:
    """Waking hours of all NPCs by what they did: each activity lasts until its end,
    the next activity of the same NPC, or the night."""
    started: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    waking = 0
    for event in events:
        if (
            event["type"] == "tick_started"
            and event["payload"]["time_of_day"] != "night"
        ):
            waking += len(event["actors"])
        if event["type"] == "activity_started":
            started.setdefault(event["actors"][0], []).append(
                (event["tick"], event["payload"]["activity"])
            )
    hours: Counter[str] = Counter()
    for runs in started.values():
        for (tick, activity), following in zip(runs, [*runs[1:], (None, None)]):
            if activity["type"] == "sleep":
                continue
            end = activity["start_tick"] + activity["duration"]
            if following[0] is not None:
                end = min(end, following[0])
            day_start = tick - tick % 24
            end = min(end, day_start + 18)  # night falls at the 18th tick
            if activity["type"] == "task":
                kind = (
                    activity["task_kind"] if activity["is_chosen"] else "imposed rest"
                )
            else:
                kind = activity["type"]
            hours[kind] += max(0, end - tick)
    hours["free"] = max(0, waking - sum(hours.values()))
    return hours


def _in_conversation(events: list[dict[str, Any]]) -> float:
    """Share of waking hours spent in a conversation, on either side. `hours talking`
    counts only the one who started it: the other keeps its own activity."""
    talking = {
        (npc, e["tick"])
        for e in events
        if e["type"] == "conversation_started"
        for npc in e["actors"]
    }
    waking = [
        (npc, e["tick"])
        for e in events
        if e["type"] == "tick_started" and e["payload"]["time_of_day"] != "night"
        for npc in e["actors"]
    ]
    return sum(hour in talking for hour in waking) / (len(waking) or 1)


def _talks(events: list[dict[str, Any]]) -> tuple[int, int, int]:
    """Conversations, those between a pair who had already talked that day, and those
    that brought a starting fact to someone who did not know it."""
    seen: set[tuple[int, frozenset[str]]] = set()
    repeated = 0
    talks = {}
    for event in events:
        if event["type"] == "conversation_started":
            pair = frozenset(event["actors"])
            day = event["tick"] // 24
            repeated += (day, pair) in seen
            seen.add((day, pair))
            talks[(event["tick"], pair)] = False
    known: set[tuple[str, str]] = set()
    for event in events:
        if event["type"] != "memory_added":
            continue
        memory, npc = event["payload"]["memory"], event["actors"][0]
        new = {s for s in memory["seed_ids"] if (s, npc) not in known}
        known |= {(s, npc) for s in memory["seed_ids"]}
        key = (event["tick"], frozenset({npc, memory["source"]}))
        if new and memory["kind"] in ("heard", "whispered") and key in talks:
            talks[key] = True
    return len(talks), repeated, sum(talks.values())


def measure(run_dir: Path, day: int | None = None) -> dict[str, Any]:
    """The numbers of one run, from its logs; of one day only with `day` (from 1).
    Facts, calls and cost are always those of the whole run."""
    events = [json.loads(line) for line in (run_dir / "events.jsonl").open()]
    if day is not None:
        events = [e for e in events if e["tick"] // 24 + 1 == day]
    summary = json.loads((run_dir / "summary.json").read_text())
    actions = [e["payload"] for e in events if e["type"] == "action"]
    requested = Counter(a["requested"]["type"] for a in actions)
    outcomes = Counter(a["outcome"] for a in actions)
    hours = _hours(events)
    chosen = [
        e["payload"]["activity"]
        for e in events
        if e["type"] == "activity_started"
        and e["payload"]["activity"]["type"] == "task"
        and e["payload"]["activity"]["is_chosen"]
    ]
    lines = [e["payload"] for e in events if e["type"] == "utterance"]
    facts = summary.get("facts", {})
    usage = summary.get("usage", {})
    total = sum(hours.values()) or 1
    decisions = sum(requested.values()) or 1
    talks, repeated, informative = _talks(events)
    return {
        "event": json.loads((run_dir / "config.json").read_text())["scenario"]["name"],
        "days": day or max((e["tick"] for e in events), default=0) // 24 + 1,
        "decisions": sum(requested.values()),
        "asked talk_to": f"{requested['talk_to'] / decisions:.0%}",
        "asked do_task": f"{requested['do_task'] / decisions:.0%}",
        "asked go_to": f"{requested['go_to'] / decisions:.0%}",
        "asked continue": f"{requested['continue'] / decisions:.0%}",
        "executed": outcomes["executed"],
        "conflicts": outcomes["conflict"],
        "drawn into talk": outcomes["interrupted"],
        "second tries": sum(a.get("attempt", 1) > 1 for a in actions),
        "invitations": sum(
            t["type"] == "invited" for a in actions for t in a["triggers"]
        ),
        "came along": sum(a["reason"] == "taken_along" for a in actions),
        "declined requests": sum(a["reason"] == "companion_declined" for a in actions),
        "agreed in talk": sum(bool(a.get("agreed_in")) for a in actions),
        "tasks started": len(chosen),
        "distinct tasks": len({t["task"].lower() for t in chosen}),
        **{
            f"hours {kind}": f"{hours[kind] / total:.0%}"
            for kind in ("work", "craft", "leisure", "expression", "rest")
        },
        "hours imposed rest": f"{hours['imposed rest'] / total:.0%}",
        "hours talking": f"{hours['talk_to'] / total:.0%}",
        "in conversation": f"{_in_conversation(events):.0%}",
        "hours walking": f"{hours['go_to'] / total:.0%}",
        "hours free": f"{hours['free'] / total:.0%}",
        "conversations": talks,
        "same pair again": repeated,
        "brought a fact": informative,
        "duties neglected": sum(e["type"] == "duty_neglected" for e in events),
        "memories added": sum(e["type"] == "memory_added" for e in events),
        "whispered lines": f"{sum(line['whisper'] for line in lines)}/{len(lines)}",
        "said to everyone": sum(bool(line.get("to_everyone")) for line in lines),
        "lines with a fact": sum(bool(line["seed_ids"]) for line in lines),
        "things examined": sum(e["type"] == "examined" for e in events),
        "findings made": sum(
            e["type"] == "examined" and bool(e["payload"]["call_id"]) for e in events
        ),
        "facts reach": ", ".join(f"{k} {v['reached']}" for k, v in facts.items())
        or "-",
        "calls": sum(summary.get("llm_calls", {}).values()),
        "cost $": usage.get("cost_usd"),
    }


def main(argv: list[str] | None = None) -> None:
    """Print one table, a column per run."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--day", type=int, help="only this day (from 1)")
    args = parser.parse_args(argv)
    columns = [measure(run, args.day) for run in args.runs]
    width = max(16, *(len(str(v)) + 2 for column in columns for v in column.values()))
    # Run folders start with their date and time: enough to tell them apart.
    print(f"{'':20s}" + "".join(f"{run.name[:15]:>{width}}" for run in args.runs))
    for key in columns[0]:
        print(f"{key:20s}" + "".join(f"{c[key]!s:>{width}}" for c in columns))


if __name__ == "__main__":
    main()

"""Add real examples from a run to docs/engine_overview.html.

Example: python scripts/make_showcase.py runs/<run folder>

Shows one decide call, one conversation, the relationship graph, one interview question (if
the run was interviewed) and some metrics. The
examples are chosen by rule, so the same run always gives the same page.
"""

import argparse
import html
import json
from pathlib import Path
from typing import Any

from affinity_graph import affinity_svg
from overview_page import EXPORT, SHOWCASE, write_page
from showcase_interview import interview_section
from showcase_metrics import metrics_section

from village.models.activity import TRIGGER_PRIORITY
from village.models.records import CallRecord, Event
from village.recording.run_dir import load_run_dir

EFFECTS = 8  # events shown after a decision


class Run:
    """The logs of one run."""

    def __init__(self, path: Path) -> None:
        self.name, self.path = path.name, path
        self.config, options = load_run_dir(path)
        self.is_mock = any(c.backend == "mock" for c in options.tasks.values())
        self.events = [Event.model_validate_json(x) for x in _lines(path, "events")]
        calls = [CallRecord.model_validate_json(x) for x in _lines(path, "calls")]
        self.calls = {call.call_id: call for call in calls}
        self.summary = json.loads((path / "summary.json").read_text("utf-8"))
        snapshots = sorted((path / "snapshots").glob("affinity_day_*.json"))
        self.affinity = [json.loads(p.read_text("utf-8")) for p in snapshots]
        self.names = {card.id: card.name for card in self.config.characters}

    def of_type(self, type: str) -> list[Event]:
        """Events of one type."""
        return [event for event in self.events if event.type == type]


def _lines(path: Path, name: str) -> list[str]:
    return (path / f"{name}.jsonl").read_text("utf-8").splitlines()


def decide_section(run: Run) -> str:
    """One call: prompt, output, and what the engine did with it."""
    decided = [a for a in run.of_type("action") if a.payload["call_id"]]
    action = max(decided, key=_interest)
    call = run.calls[action.payload["call_id"]]
    npc = run.names[call.npc]
    prompts = "".join(
        f"<details><summary>{m.role} message ({len(m.content)} characters)</summary>"
        f"<pre>{_text(m.content)}</pre></details>"
        for m in call.messages
    )
    shown = ("outcome", "reason", "executed", "intention_id", "seed_ids")
    shown += ("exposed_seed_ids", "dropped", "call_id")
    result = {key: action.payload[key] for key in shown}
    executed = result["executed"] or {}
    result["executed"] = {k: v for k, v in executed.items() if v is not None}
    triggers = "; ".join(
        f"<code>{t['type']}</code> {_text(t['detail'])}"
        for t in action.payload["triggers"]
    )
    effects = "".join(f"<li>{line}</li>" for line in _effects(run, action))
    return (
        f'<section id="example-decide"><h2>Example: one decide call</h2>'
        f"<p>{npc}, tick {call.tick}. Why now: {triggers}</p>"
        f"<h3>Rendered prompt</h3>{prompts}"
        f"<h3>Model output</h3><pre>{_json(json.loads(call.raw_output))}</pre>"
        "<h3>What the engine did with it</h3>"
        f"<p>The <code>action</code> event:</p><pre>{_json(result)}</pre>"
        f"<p>The next events it caused:</p><ul>{effects}</ul></section>"
    )


def _interest(action: Event) -> tuple[int, int, int]:
    """Prefer an executed, interrupting choice with a traced seed; then the first one."""
    payload = action.payload
    kinds = {t["type"] for t in payload["triggers"]}
    good = payload["outcome"] == "executed" and payload["executed"]["type"] == "do_task"
    return (
        4 * good + 2 * (TRIGGER_PRIORITY[0] in kinds) + 1 * payload["was_interrupted"],
        len(payload["seed_ids"]),
        -action.seq,
    )


def _effects(run: Run, action: Event) -> list[str]:
    found = []
    for event in run.events[action.seq + 1 :]:
        # The next action is another NPC's turn, unless talking starts afterwards.
        if event.tick != action.tick or event.type in ("action", "utterance"):
            break
        if event.type == "activity_interrupted":
            break
        payload = event.payload
        detail = ""
        if "memory" in payload:
            memory = payload["memory"]
            detail = f"“{memory['content']}” (importance {memory['importance']})"
        elif "activity" in payload:
            activity = payload["activity"]
            detail = (
                f"{activity['task'] or activity['type']}, {activity['duration']} ticks"
            )
        who = ", ".join(run.names[npc] for npc in event.actors)
        found.append(f"<code>{event.type}</code> {who}: {_text(detail)}")
    return found[:EFFECTS]


def conversation_section(run: Run) -> str:
    """One whole conversation, with a whisper if there is one."""
    spoken: dict[str, list[Event]] = {}
    for line in run.of_type("utterance"):
        if line.payload["conversation_id"] is None:
            continue  # said to everyone, not part of a conversation
        spoken.setdefault(line.payload["conversation_id"], []).append(line)
    if not spoken:
        return ""
    chosen = max(spoken, key=lambda key: _variety(spoken[key]))
    started, ended = (
        next(e for e in run.of_type(t) if e.payload["conversation_id"] == chosen)
        for t in ("conversation_started", "conversation_ended")
    )
    first, second = (run.names[npc] for npc in started.actors)
    place = started.payload["location"]
    return (
        '<section id="example-conversation"><h2>Example: one conversation</h2>'
        f"<p>{first} goes to {second} at <code>{place}</code>, tick {started.tick}. "
        f"Topic: “{_text(started.payload['topic'])}”. Ended: "
        f"<code>{ended.payload['why']}</code>.</p>"
        + "".join(_line(run, line) for line in spoken[chosen])
        + "</section>"
    )


def _variety(lines: list[Event]) -> tuple[bool, bool, int, int]:
    whispers = {line.payload["whisper"] for line in lines}
    heard = any(x.payload["overheard_by"] or x.payload["noticed_by"] for x in lines)
    return len(whispers) == 2 and heard, True in whispers, len(lines), -lines[0].seq


def _line(run: Run, line: Event) -> str:
    payload = line.payload
    whisper = payload["whisper"]
    around = payload["noticed_by"] if whisper else payload["overheard_by"]
    people = ", ".join(run.names[npc] for npc in around) or "nobody"
    caught = "noticed, without the content, by" if whisper else "overheard by"
    seeds = payload["seed_ids"]
    told = f"; passes on {', '.join(seeds)}" if seeds else ""
    return (
        f'<div class="line{" whisper" if whisper else ""}">'
        f"<strong>{run.names[line.actors[0]]}</strong>"
        f"{' whispers' if whisper else ''}: {_text(payload['text'])}"
        f"<small>{payload['emotion']}; {caught} {people}{told}</small></div>"
    )


def graph_section(run: Run) -> str:
    """The relationship graph at both ends of the run, also saved as files."""
    roles = {slot: role.name for role in run.config.roles for slot in role.slots}
    labels = {
        r.character: (run.names[r.character], roles[r.slot])
        for r in run.config.village.residents
    }
    figures = []
    for when, data in (("start", run.affinity[0]), ("end", run.affinity[-1])):
        svg = affinity_svg(data["affinity"], labels, f"graph-{when}")
        (EXPORT / f"relationships_{when}.svg").write_text(svg, encoding="utf-8")
        day = "Start of day 1" if when == "start" else f"End of day {data['day']}"
        figures.append(f"<figure><figcaption>{day}</figcaption>{svg}</figure>")
    return (
        '<section id="example-graph"><h2>Example: the relationship graph</h2>'
        f'<div class="pair">{"".join(figures)}</div>'
        "<p>An arrow goes from the one who feels to the one it is about. Blue: positive "
        "affinity; red: negative; thickness: |affinity|, from 1 to 5. Neutral pairs "
        "have no arrow.</p></section>"
    )


def build_showcase(run: Run) -> str:
    """The HTML of all examples."""
    models = ", ".join(
        sorted({m for names in run.summary["models"].values() for m in names})
    )
    notice = (
        f"<p>These examples come from the run <code>{run.name}</code> "
        f"(model: {_text(models)}).</p>"
    )
    if run.is_mock:
        notice += (
            '<p class="warning">The mock backend answers at random from a few templates. '
            "These examples show the real formats and mechanics of the engine; they say "
            "nothing about how well a model plays.</p>"
        )
    first, *others = (
        decide_section(run),
        conversation_section(run),
        graph_section(run),
        interview_section(run.path, run.names),
        metrics_section(run.summary),
    )
    return first.replace("</h2>", f"</h2>{notice}", 1) + "".join(others)


def _text(value: str) -> str:
    return html.escape(value, quote=False)


def _json(value: Any) -> str:
    return _text(json.dumps(value, indent=2, ensure_ascii=False))


def main(argv: list[str] | None = None) -> None:
    """Write the examples of a run and rebuild the page."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", type=Path, help="a finished run folder")
    args = parser.parse_args(argv)
    EXPORT.mkdir(exist_ok=True)
    SHOWCASE.write_text(build_showcase(Run(args.run)), encoding="utf-8")
    print(f"Page: {write_page()}")


if __name__ == "__main__":
    main()

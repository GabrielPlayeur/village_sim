"""Figures and small tables of the report and the slides, from the archived runs.

From the repository root, without any model (needs matplotlib):
    python scripts/runs_archive.py unpack
    python scripts/plot_deliverables.py

Writes evaluation/results/edge_events.csv (the 4B and the teacher, event by event),
evaluation/results/repetition.csv (lines that repeat an earlier line of the same conversation),
evaluation/results/refusals.csv (what a refused decision named) and the figures in deliverables/figures/.
"""

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from behaviour_report import _hours
from behaviour_summary import SETS, TEACHER

RUNS = Path("runs/eval")
RESULTS = Path("evaluation/results")
OUT = Path("deliverables/figures")
LOST, TALK, OWN, INK = "#C8401F", "#1F5FA8", "#D8DADF", "#23253A"
SIZES = ["0.8B", "2B", "4B", "9B"]
BOX = {"facecolor": "white", "edgecolor": "none", "pad": 0.4}
AWAKE, DAYS = 18, 5
PHONE = "edge/{}/*_edge_tiktok_*/"


def events_of(run: Path) -> list[dict[str, Any]]:
    with (run / "events.jsonl").open(encoding="utf-8") as lines:
        return [json.loads(line) for line in lines]


def model_of(run: Path) -> str:
    return "Teacher" if run.parent.name in TEACHER else run.parent.name


def lines_of(events: list[dict[str, Any]]) -> tuple[int, int]:
    """Lines said in conversations, and those already said word for word in the same one."""
    said: dict[str, set[str]] = defaultdict(set)
    total = repeated = 0
    for event in events:
        talk = event["payload"].get("conversation_id")
        if event["type"] != "utterance" or not talk:
            continue
        words = re.sub(r"\W+", " ", event["payload"]["text"].lower()).strip()
        total += 1
        repeated += words in said[talk]
        said[talk].add(words)
    return total, repeated


def refusals_of(run: Path, events: list[dict[str, Any]]) -> Counter[str]:
    """Refused decisions by what their target was, when the engine did not know it."""
    start = events[0]["payload"]
    places = {*start["locations"], *start["locations"].values()}
    config = (run / "config.json").read_text(encoding="utf-8")
    people = {*start["npcs"], *re.findall(r'"name": "([^"]+)"', config)} - places
    counts: Counter[str] = Counter()
    for event in events:
        if event["type"] != "action" or event["payload"]["outcome"] != "illegal":
            continue
        counts["refused"] += 1
        if event["payload"]["reason"] != "unknown_target":
            counts["other_reason"] += 1
            continue
        target = event["payload"]["requested"]["target"] or ""
        # "the farm (farm)" is the place "the farm"
        forms = {target, re.sub(r"\s*\([^)]*\)\s*$", "", target)}
        if forms & places:
            counts["place_as_target"] += 1
        elif forms & people:
            counts["name_instead_of_id"] += 1
        elif target == "everyone":
            counts["walk_to_everyone"] += 1
        else:
            counts["unknown"] += 1
    return counts


def write(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def tables() -> None:
    by_event, spoken, refused = [], defaultdict(Counter), defaultdict(Counter)
    for name, pattern in SETS.items():
        for run in sorted(r for r in RUNS.glob(pattern) if r.is_dir()):
            events, model = events_of(run), model_of(run)
            lines, repeated = lines_of(events)
            spoken[model].update(lines=lines, repeated=repeated)
            refused[model].update(refusals_of(run, events))
            if name == "edge" and ("4B" in model or model == "Teacher"):
                hours = _hours(events)
                by_event.append(
                    {
                        "event": run.name.split("_edge_")[1].rsplit("_", 2)[0],
                        "model": model,
                        "hours_lost": round(
                            hours["imposed rest"] / sum(hours.values()), 3
                        ),
                        "conversations": sum(
                            e["type"] == "conversation_started" for e in events
                        ),
                        "lines": lines,
                    }
                )
    write(RESULTS / "edge_events.csv", by_event)
    write(
        RESULTS / "repetition.csv",
        [
            {
                "model": model,
                "lines": c["lines"],
                "repeated": c["repeated"],
                "share": round(c["repeated"] / c["lines"], 4),
            }
            for model, c in sorted(spoken.items())
        ],
    )
    kinds = (
        "refused",
        "name_instead_of_id",
        "place_as_target",
        "walk_to_everyone",
        "unknown",
        "other_reason",
    )
    write(
        RESULTS / "refusals.csv",
        [{"model": m, **{k: c[k] for k in kinds}} for m, c in sorted(refused.items())],
    )


def villager_hours(run: Path) -> tuple[list[str], dict[tuple[str, int], str]]:
    """What each villager does at each waking hour: lost, talk or own."""
    events = events_of(run)
    names = list(events[0]["payload"]["npcs"])
    state = {}
    for event in events:
        tick = event["tick"]
        if event["type"] == "activity_started":
            activity, npc = event["payload"]["activity"], event["actors"][0]
            kind = "own" if activity["is_chosen"] else "lost"
            end = min(tick - tick % 24 + AWAKE, tick + activity["duration"])
            for hour in range(tick, end):
                state[npc, hour] = kind
    for event in events:
        if event["type"] == "conversation_started":
            for npc in event["actors"]:
                state[npc, event["tick"]] = "talk"
    return names, state


def timeline(path: Path, font: str, size: float, figsize: tuple[float, float]) -> None:
    """Same story and seed for the 4B before and after training: one row per villager."""
    plt.rcParams.update(
        {"font.family": font, "font.size": size, "svg.fonttype": "path"}
    )
    fig, axes = plt.subplots(2, 1, figsize=figsize, sharex=True)
    colors = {"lost": LOST, "talk": TALK, "own": OWN}
    for axis, model, title in zip(
        axes,
        ("Qwen3.5-4B-base", "Qwen3.5-4B-v1"),
        ("4B before fine-tuning", "4B after fine-tuning"),
    ):
        run = next(RUNS.glob(PHONE.format(model)))
        names, state = villager_hours(run)
        for row, npc in enumerate(names):
            for day in range(DAYS):
                for hour in range(AWAKE):
                    kind = state.get((npc, day * 24 + hour), "own")
                    axis.add_patch(
                        plt.Rectangle(
                            (day * (AWAKE + 1) + hour + 0.04, row + 0.1),
                            0.92,
                            0.8,
                            color=colors[kind],
                            lw=0,
                        )
                    )
        axis.set_xlim(0, DAYS * (AWAKE + 1) - 1)
        axis.set_ylim(len(names), 0)
        axis.set_yticks(
            [i + 0.5 for i in range(len(names))], [n.title() for n in names]
        )
        axis.set_title(title, loc="left", fontweight="bold", fontsize=size * 1.12)
        axis.tick_params(length=0)
        axis.spines[:].set_visible(False)
    axes[1].set_xticks(
        [d * (AWAKE + 1) + AWAKE / 2 for d in range(DAYS)],
        [f"Day {d + 1}" for d in range(DAYS)],
    )
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (LOST, TALK, OWN)]
    fig.legend(
        handles,
        ["Hour lost to an impossible action", "In a conversation", "Busy or free"],
        loc="lower center",
        ncol=3,
        frameon=False,
        handlelength=1,
        handleheight=1,
    )
    fig.tight_layout(rect=(0, 0.055, 1, 1), h_pad=1.2)
    fig.savefig(path, dpi=220, transparent=path.suffix == ".png")
    plt.close(fig)


def behaviour(path: Path) -> None:
    """Hours lost before and after training, for both sets of events."""
    with (RESULTS / "behaviour.csv").open(encoding="utf-8") as source:
        lost = {
            (r["events"], r["model"]): float(r["imposed_rest_share"]) * 100
            for r in csv.DictReader(source)
        }
    fig, axes = plt.subplots(1, 2, figsize=(6.5, 2.5), sharey=True)
    for axis, events, title in zip(
        axes, SETS, ("Missing coin (36 runs)", "Edge cases (45 runs)")
    ):
        for x, size in enumerate(SIZES):
            base = lost[events, f"Qwen3.5-{size}-base"]
            tuned = lost[events, f"Qwen3.5-{size}-v1"]
            for shift, value, color in ((-0.19, base, LOST), (0.19, tuned, TALK)):
                axis.bar(x + shift, value, 0.34, color=color)
                axis.text(
                    x + shift,
                    value + 2,
                    f"{value:.0f}",
                    ha="center",
                    zorder=5,
                    bbox=BOX,
                )
        axis.axhline(lost[events, "Teacher"], color=INK, lw=1, ls=(0, (4, 3)))
        axis.set_xticks(range(4), SIZES)
        axis.set_title(title)
        axis.set_ylim(0, 95)
        axis.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Waking hours lost (%)")
    fig.legend(
        [
            plt.Rectangle((0, 0), 1, 1, color=LOST),
            plt.Rectangle((0, 0), 1, 1, color=TALK),
            plt.Line2D([], [], color=INK, lw=1, ls=(0, (4, 3))),
        ],
        ["Base", "Fine-tuned", "Teacher"],
        loc="lower center",
        ncol=3,
        frameon=False,
    )
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def interviews(path: Path) -> None:
    """The four interview scores by size; the teacher is the dashed line."""
    table = (RESULTS / "overview.md").read_text(encoding="utf-8")
    table = table.split("## Mean score by model")[1].split("##")[0]
    score = {
        cells[0]: [float(c.split()[0]) for c in cells[1:]]
        for line in table.splitlines()
        if line.startswith("| ") and "(" in line
        for cells in [[c.strip() for c in line.strip("| ").split("|")]]
    }
    fig, axes = plt.subplots(1, 4, figsize=(6.5, 2.35), sharey=True)
    names = (
        "Faithfulness",
        "Character\nconsistency",
        "Plausibility",
        "Temporal\ncoherence",
    )
    for k, (axis, name) in enumerate(zip(axes, names)):
        axis.axhline(score["Teacher"][k], color=INK, lw=1, ls=(0, (4, 3)))
        axis.plot(
            [score[f"{s}-base"][k] for s in SIZES],
            "s--",
            color=LOST,
            ms=5,
            lw=1,
            mfc="white",
        )
        axis.plot(
            [score[f"{s}-v1"][k] for s in SIZES], "o-", color=TALK, ms=5.5, lw=1.6
        )
        axis.set_xticks(range(4), SIZES)
        axis.set_xlim(-0.35, 3.35)
        axis.set_ylim(2.5, 5)
        axis.set_title(name)
        axis.grid(axis="y", color="#E4E5E9", lw=0.6)
        axis.set_axisbelow(True)
        axis.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Mean score (1 to 5)")
    fig.legend(
        [
            plt.Line2D([], [], color=LOST, marker="s", mfc="white", ls="--", lw=1),
            plt.Line2D([], [], color=TALK, marker="o", lw=1.6),
            plt.Line2D([], [], color=INK, lw=1, ls=(0, (4, 3))),
        ],
        ["Base", "Fine-tuned", "Teacher"],
        loc="lower center",
        ncol=3,
        frameon=False,
    )
    fig.tight_layout(rect=(0, 0.09, 1, 1), w_pad=0.6)
    fig.savefig(path)
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tables()
    timeline(OUT / "timeline_slide.png", "Liberation Sans", 15, (12.1, 5.6))
    timeline(OUT / "timeline.svg", "Times New Roman", 10, (6.5, 3.9))
    behaviour(OUT / "behaviour.svg")
    interviews(OUT / "interviews.svg")


if __name__ == "__main__":
    main()

"""Measure how much the stories of several runs of one scenario diverge.

Example: python scripts/compare_runs.py runs/*_inspire_party_*

Distances go from 0 (same story) to 1 (nothing in common), averaged over all pairs of
runs. "n/a" means that no run had anything to compare.
"""

import argparse
import json
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from statistics import mean
from typing import Any

from village.agents.retrieval import keywords

AFFINITY_RANGE = 10  # from -5 to 5


@dataclass
class Story:
    """What we compare about one run."""

    name: str
    scenario: str
    seed: int
    village: dict[str, Any]
    gatherings: set[tuple[Any, ...]]  # (day, location, attendee)
    rumor_paths: set[tuple[str, ...]]  # (rumor, from, to)
    intentions: dict[str, set[str]]  # NPC -> keywords of everything it intended
    affinity: dict[str, dict[str, int]]  # at the end of the run


def load_story(run_dir: Path) -> Story:
    """Read a run folder."""
    config = json.loads((run_dir / "config.json").read_text("utf-8"))
    scenario = config["scenario"]
    with (run_dir / "events.jsonl").open(encoding="utf-8") as lines:
        events = [json.loads(line) for line in lines]
    intentions: dict[str, set[str]] = {
        card["id"]: set() for card in config["characters"]
    }
    for event in events:
        payload = event["payload"]
        if event["type"] == "reflect":
            for intention in payload["intentions"]:
                intentions[intention["npc"]] |= keywords(intention["text"])
    summary = json.loads((run_dir / "summary.json").read_text("utf-8"))
    ticks_per_day = scenario["settings"]["ticks_per_day"]
    last_affinity = sorted((run_dir / "snapshots").glob("affinity_day_*.json"))[-1]
    affinity = json.loads(last_affinity.read_text("utf-8"))["affinity"]
    return Story(
        run_dir.name,
        scenario["name"],
        scenario["seed"],
        config["village"],
        {
            (found["start_tick"] // ticks_per_day + 1, found["location"], npc)
            for found in summary["gatherings"]["details"]
            for npc in found["attendees"]
        },
        {
            (rumor_id, step["from"], step["npc"])
            for rumor_id, rumor in summary["rumors"].items()
            for step in rumor["spread"]
            if step["via"] != "god"  # the same in every run
        },
        intentions,
        affinity,
    )


def set_distance(a: set, b: set) -> float | None:
    """Share of elements that are not common (Jaccard distance)."""
    return 1 - len(a & b) / len(a | b) if a | b else None


def affinity_distance(a: Story, b: Story) -> float:
    """Mean gap between final affinities, as a share of the whole scale."""
    gaps = [
        abs(score - b.affinity[npc][other])
        for npc, row in a.affinity.items()
        for other, score in row.items()
    ]
    return mean(gaps) / AFFINITY_RANGE


def intention_distance(a: Story, b: Story) -> float | None:
    """Keyword distance of each NPC's intentions, averaged over NPCs.

    Exact texts would almost never match, even when two stories are the same.
    """
    distances = [
        set_distance(a.intentions[npc], b.intentions[npc]) for npc in a.affinity
    ]
    known = [distance for distance in distances if distance is not None]
    return mean(known) if known else None


def compare(stories: list[Story]) -> dict[str, float | None]:
    """Mean distance over all pairs of runs, for each aspect of the story."""
    pairs = list(combinations(stories, 2))
    distances = {
        "gatherings": [set_distance(a.gatherings, b.gatherings) for a, b in pairs],
        "rumor_paths": [set_distance(a.rumor_paths, b.rumor_paths) for a, b in pairs],
        "intentions": [intention_distance(a, b) for a, b in pairs],
        "final_affinity": [affinity_distance(a, b) for a, b in pairs],
    }
    result = {}
    for aspect, values in distances.items():
        known = [value for value in values if value is not None]
        result[aspect] = round(mean(known), 3) if known else None
    return result


def main(argv: list[str] | None = None) -> None:
    """Print the comparison, or write it as JSON."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path, nargs="+", help="run folders")
    parser.add_argument("--json", type=Path, help="also write the result here")
    args = parser.parse_args(argv)
    stories = [load_story(run) for run in args.runs]
    if len(stories) < 2:
        parser.error("at least two runs are needed")
    if len({story.scenario for story in stories}) > 1:
        parser.error("all runs must come from the same scenario")
    if any(story.village != stories[0].village for story in stories):
        parser.error("all runs must use the same village")

    print(f"Scenario {stories[0].scenario}, {len(stories)} runs")
    for story in stories:
        print(f"  seed {story.seed}: {story.name}")
    result = compare(stories)
    print("Mean distance between runs (0 = same story, 1 = nothing in common):")
    for aspect, value in result.items():
        print(f"  {aspect:15} {'n/a' if value is None else value}")
    if args.json:
        args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

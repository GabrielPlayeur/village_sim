"""Generate events: a lore, eight new characters and their relationships, one YAML each.

Examples:
  python scripts/build_village.py --seed 7          # config/events/drafts/<lore>_7.yaml
  python scripts/build_village.py --seed 1 --count 20           # seeds 1 to 20
  python scripts/build_village.py --seed 3 --lore potion --split test --out-dir /tmp
  python scripts/build_village.py --twin config/events/rumor_4.yaml --lore dragon
      # the same people in another story: rumor_4 must be written; goals become TODO

The same seed and options always give the same file. Fields that only a writer can fill
say TODO: see docs/engine_overview.html. Check the result with --check, then move it from
config/events/drafts/ to config/events/, which only holds events ready to run.
"""

import argparse
import sys
from pathlib import Path
from typing import Any, get_args

import yaml

from village.building.build import build_event, twin_event
from village.config import check_event, load_event
from village.library import load_library
from village.models.event import EventFile, todos
from village.models.village import Split

CONFIG = Path(__file__).parent.parent / "config"
CHARACTER_ORDER = (
    "id", "slot", "name", "role", "house", "age", "sociability", "traits",
    "speech_style", "backstory", "routine", "goals", "secret", "knowledge_limits",
)  # fmt: skip


def dump(event: EventFile) -> str:
    """YAML text of an event file, in the order a reader expects."""
    data: dict[str, Any] = event.model_dump(exclude={"settings"})
    data["characters"] = [
        {key: character[key] for key in CHARACTER_ORDER}
        for character in data["characters"]
    ]
    for fact in data["facts"]:
        del fact["seed_id"]  # numbered when the event is loaded
    text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)
    command = f"--seed {event.seed}{' --split test' if event.split == 'test' else ''}"
    if event.twin_of:
        command = f"--twin {event.twin_of} --lore {event.lore}"
    header = (
        f"# Written by scripts/build_village.py {command}.\n"
        "# Replace every TODO (docs/engine_overview.html), then:"
        " python scripts/build_village.py --check <this file>\n"
    )
    return header + text


def check(path: Path, config_dir: Path) -> str | None:
    """What keeps an event file from running, or None when it is ready."""
    try:
        event = load_event(path)
        check_event(event, load_library(config_dir))
    except (ValueError, OSError) as error:
        return str(error)
    left = todos(event)
    if left:
        return (
            f"{len(left)} TODO left: {', '.join(left[:3])}{', ...' * (len(left) > 3)}"
        )
    return None


def main(argv: list[str] | None = None) -> None:
    """Build events and write them, or check finished ones."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int)
    parser.add_argument("--count", type=int, default=1, help="consecutive seeds")
    parser.add_argument("--lore", help="a lore id of config/lores.yaml; else drawn")
    parser.add_argument("--split", choices=get_args(Split), default="train")
    parser.add_argument("--out-dir", type=Path, default=CONFIG / "events" / "drafts")
    parser.add_argument("--config-dir", type=Path, default=CONFIG)
    parser.add_argument("--force", action="store_true", help="overwrite existing files")
    parser.add_argument("--check", type=Path, nargs="+", metavar="EVENT")
    parser.add_argument(
        "--twin", type=Path, metavar="EVENT", help="same people as EVENT, with --lore"
    )
    args = parser.parse_args(argv)
    if args.check:
        problems = {path: check(path, args.config_dir) for path in args.check}
        for path, problem in problems.items():
            print(f"{path}: {problem or 'ready'}")
        sys.exit(1 if any(problems.values()) else 0)
    if args.seed is None and args.twin is None:
        parser.error("give --seed, --twin or --check")
    if args.twin is not None and args.lore is None:
        parser.error("--twin needs --lore")
    try:
        library = load_library(args.config_dir)
        if args.twin is not None:
            events = [twin_event(library, load_event(args.twin), args.lore)]
        else:
            events = [
                build_event(library, seed, args.split, args.lore)
                for seed in range(args.seed, args.seed + args.count)
            ]
    except ValueError as error:
        sys.exit(str(error))
    outs = [args.out_dir / f"{event.id}.yaml" for event in events]
    existing = [str(out) for out in outs if out.exists()]
    if existing and not args.force:
        sys.exit(f"{existing[0]} exists: it may hold written backstories (--force)")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for event, out in zip(events, outs):
        out.write_text(dump(event), encoding="utf-8")
        cast = ", ".join(f"{c.id} ({c.slot})" for c in event.characters)
        print(f"{out}: {len(todos(event))} TODO. {cast}")


if __name__ == "__main__":
    main()

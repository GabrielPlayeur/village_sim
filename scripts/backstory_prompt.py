"""Print the prompt that asks a model to fill the TODOs of an event file.

Example:
  python scripts/backstory_prompt.py config/events/treasure_7.yaml > prompt.txt

Give prompt.txt to any capable model, save its answer over the event file, then run
python scripts/build_village.py --check config/events/treasure_7.yaml

The prompt also lists the secrets and backstories already written in the finished events
(config/events/*.yaml, or --avoid), so that the writer does not tell the same stories again.
"""

import argparse
import sys
from pathlib import Path

from village.config import load_event
from village.models.event import TODO, EventFile

CONFIG = Path(__file__).parent.parent / "config"
INSTRUCTIONS = CONFIG / "backstory_instructions.md"
MAX_IDEAS = 60  # lines, to keep the prompt short


def used_ideas(events: list[EventFile]) -> list[str]:
    """Secrets and first sentences of backstories already written elsewhere."""
    ideas = []
    for event in events:
        for c in event.characters:
            if c.secret and TODO not in c.secret:
                ideas.append(f"secret: {c.secret}")
            if TODO not in c.backstory:
                ideas.append(f"story: {c.backstory.split('. ')[0].rstrip('.')}.")
    return list(dict.fromkeys(ideas))[-MAX_IDEAS:]


def prompt(event_text: str, ideas: list[str] = ()) -> str:
    """The instructions, the ideas to avoid, then the file to complete."""
    instructions = INSTRUCTIONS.read_text(encoding="utf-8").strip()
    avoid = ""
    if ideas:
        lines = "\n".join(f"- {idea}" for idea in ideas)
        avoid = (
            "\n\nOther villages of the same dataset already use these ideas. Do not "
            "reuse them, nor anything close: every village must tell new stories.\n"
            f"{lines}"
        )
    return f"{instructions}{avoid}\n\n```yaml\n{event_text.strip()}\n```\n"


def main(argv: list[str] | None = None) -> None:
    """Print the prompt of one event file."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("event", type=Path)
    parser.add_argument(
        "--avoid",
        type=Path,
        nargs="*",
        help="finished events whose ideas not to reuse (default: config/events/*.yaml)",
    )
    args = parser.parse_args(argv)
    text = args.event.read_text(encoding="utf-8")
    if "TODO" not in text:
        sys.exit(f"{args.event} has no TODO left")
    paths = (
        sorted((CONFIG / "events").glob("*.yaml")) if args.avoid is None else args.avoid
    )
    me = load_event(args.event)
    others = [load_event(path) for path in paths]
    # A twin shares its people on purpose.
    others = [
        e for e in others if me.id not in (e.id, e.twin_of) and e.id != me.twin_of
    ]
    print(prompt(text, used_ideas(others)), end="")


if __name__ == "__main__":
    main()
